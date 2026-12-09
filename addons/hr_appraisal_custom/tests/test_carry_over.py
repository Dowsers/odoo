# -*- coding: utf-8 -*-
from datetime import date

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

# What an employee answers during a professional interview: the next interview can start from it.
PROFESSIONAL_ANSWERS = (
    'desired_job',
    'desired_job_notes',
    'mobility_long',
    'mobility_short',
    'mobility_notes',
    'career_preferences',
    'career_ambitions',
    'career_notes',
    'training_scheme',
    'training_scheme_notes',
    'training_progress',
    'training_usable',
    'training_relevant',
    'training_evaluation_notes',
    'values_awareness',
    'values_notes',
    'csr_awareness',
    'csr_notes',
)
# What belongs to the interview of the day: it is never taken from the previous one.
PROFESSIONAL_OWN_FIELDS = (
    'site',
    'notes',
    'interview_notes',
    'employee_acknowledgment',
    'employee_comment',
    'employee_date',
    'evaluator_date',
)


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


@tagged('post_install', '-at_install')
class TestProfessionalCarryOver(TransactionCase):
    """A professional interview can start from the answers of the previous one. On request, each
    answer that is still empty gets the answer given last time, and the training needs are listed
    again. Nothing typed is replaced, and nothing is carried over without the request of a user
    who may read the previous interview."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Appraisal = cls.env['hr.appraisal.custom']
        cls.employee = cls.env['hr.employee'].create({'name': 'Interview Employee'})
        cls.previous = cls.Appraisal.create({
            'employee_id': cls.employee.id,
            'appraisal_type': 'professional',
            'interview_date': date(2025, 12, 17),
            'state': 'done',
            'site': 'Head office',
            'desired_job': 'Stay in the same job',
            'desired_job_notes': 'For two more years',
            'mobility_long': 'no',
            'mobility_short': 'yes',
            'mobility_notes': 'Within the country',
            'career_preferences': 'Attend conferences',
            'career_ambitions': 'Lead a team',
            'career_notes': 'To review next year',
            'training_need_ids': [
                (0, 0, {
                    'sequence': 1,
                    'name': 'Formal methods',
                    'details': 'Two days',
                    'category': 'Job skills',
                    'priority': '1',
                    'notes': 'Before summer',
                }),
                (0, 0, {'sequence': 2, 'name': 'Public speaking', 'priority': '2'}),
            ],
            'training_scheme': 'None',
            'training_scheme_notes': 'Internal courses',
            'training_progress': 'Yes',
            'training_usable': 'Partly',
            'training_relevant': 'Yes',
            'training_evaluation_notes': 'One course followed',
            'values_awareness': 'yes',
            'values_notes': 'Team spirit',
            'csr_awareness': 'no',
            'csr_notes': 'To be presented',
            'notes': 'Notes of the 2025 interview',
            'interview_notes': 'Held remotely',
            'employee_acknowledgment': 'without_reservation',
            'employee_comment': 'Nothing to add',
            'employee_date': date(2025, 12, 18),
            'evaluator_date': date(2025, 12, 17),
        })

    def new_interview(self, **values):
        return self.Appraisal.create({
            'employee_id': self.employee.id,
            'appraisal_type': 'professional',
            'interview_date': date(2026, 12, 10),
            **values,
        })

    def employee_with_user(self, login):
        user = new_test_user(self.env, login=login, groups='base.group_user')
        return self.env['hr.employee'].create({'name': login, 'user_id': user.id})

    def test_new_interview_starts_empty(self):
        interview = self.new_interview()

        self.assertEqual(interview.previous_appraisal_id, self.previous)
        for name in PROFESSIONAL_ANSWERS:
            with self.subTest(answer=name):
                self.assertFalse(interview[name], "the answers are only carried over on request")
        self.assertFalse(interview.training_need_ids)

    def test_answers_are_carried_over_on_request(self):
        interview = self.new_interview()
        interview.action_prefill()

        for name in PROFESSIONAL_ANSWERS:
            with self.subTest(answer=name):
                self.assertTrue(self.previous[name], "the previous interview of the test answers everything")
                self.assertEqual(interview[name], self.previous[name])
        self.assertIn('Answers carried over from the previous interview.', interview.message_ids[0].body)

    def test_training_needs_are_listed_again(self):
        interview = self.new_interview()
        interview.action_prefill()

        self.assertEqual(interview.training_need_ids.mapped('name'), ['Formal methods', 'Public speaking'])
        need = interview.training_need_ids[0]
        self.assertEqual(need.details, 'Two days')
        self.assertEqual(need.category, 'Job skills')
        self.assertEqual(need.priority, '1')
        self.assertEqual(need.notes, 'Before summer')

    def test_what_belongs_to_the_previous_interview_stays_there(self):
        interview = self.new_interview()
        interview.action_prefill()

        for name in PROFESSIONAL_OWN_FIELDS:
            with self.subTest(field=name):
                self.assertTrue(self.previous[name])
                self.assertFalse(interview[name])
        self.assertEqual(interview.state, 'draft')
        self.assertEqual(interview.interview_date, date(2026, 12, 10))

    def test_previous_interview_is_left_untouched(self):
        interview = self.new_interview()
        interview.action_prefill()
        interview.desired_job = 'Another job'
        interview.training_need_ids[0].name = 'Renamed this year'

        self.assertEqual(self.previous.desired_job, 'Stay in the same job')
        self.assertEqual(self.previous.training_need_ids.mapped('name'), ['Formal methods', 'Public speaking'])

    def test_carry_over_keeps_what_was_typed(self):
        interview = self.new_interview(
            desired_job='Become an architect',
            csr_awareness='yes',
            training_need_ids=[(0, 0, {'name': 'Formal methods', 'details': 'Typed this year'})],
        )
        interview.action_prefill()

        self.assertEqual(interview.desired_job, 'Become an architect')
        self.assertEqual(interview.csr_awareness, 'yes')
        self.assertEqual(interview.career_ambitions, 'Lead a team', "an answer left empty gets the previous one")
        self.assertCountEqual(interview.training_need_ids.mapped('name'), ['Formal methods', 'Public speaking'])
        typed = interview.training_need_ids.filtered(lambda need: need.name == 'Formal methods')
        self.assertEqual(typed.details, 'Typed this year')

    def test_carry_over_twice_adds_nothing(self):
        interview = self.new_interview()
        interview.action_prefill()
        messages = len(interview.message_ids)
        interview.action_prefill()

        self.assertEqual(len(interview.training_need_ids), 2)
        self.assertEqual(len(interview.message_ids), messages, "nothing was carried over the second time")

    def test_carry_over_an_interview_created_before_the_previous_one_was_recorded(self):
        employee = self.env['hr.employee'].create({'name': 'Late Interview Employee'})
        current = self.Appraisal.create({
            'employee_id': employee.id,
            'appraisal_type': 'professional',
            'interview_date': date(2026, 12, 10),
        })
        earlier = self.Appraisal.create({
            'employee_id': employee.id,
            'appraisal_type': 'professional',
            'interview_date': date(2025, 12, 17),
            'state': 'done',
            'desired_job': 'Answer recorded afterwards',
        })

        current.invalidate_recordset(['previous_appraisal_id'])
        current.action_prefill()

        self.assertEqual(current.previous_appraisal_id, earlier)
        self.assertEqual(current.desired_job, 'Answer recorded afterwards')
        self.assertFalse(earlier.previous_appraisal_id, "an interview held later is not a previous interview")

    def test_first_interview_takes_nothing(self):
        employee = self.env['hr.employee'].create({'name': 'First Interview Employee'})
        interview = self.Appraisal.create({'employee_id': employee.id, 'appraisal_type': 'professional'})
        messages = len(interview.message_ids)
        interview.action_prefill()

        self.assertFalse(interview.previous_appraisal_id)
        self.assertFalse(interview.desired_job)
        self.assertFalse(interview.training_need_ids)
        self.assertEqual(len(interview.message_ids), messages)

    def test_cancelled_interview_is_not_a_previous_interview(self):
        self.previous.state = 'cancel'
        interview = self.new_interview()
        interview.action_prefill()

        self.assertFalse(interview.previous_appraisal_id)
        self.assertFalse(interview.desired_job)

    def test_annual_appraisal_takes_nothing_from_a_professional_interview(self):
        appraisal = self.Appraisal.create({'employee_id': self.employee.id, 'interview_date': date(2026, 12, 10)})
        appraisal.action_prefill()

        self.assertFalse(appraisal.previous_appraisal_id)
        self.assertFalse(appraisal.desired_job)
        self.assertFalse(appraisal.training_need_ids)

    def test_manager_of_the_employee_carries_the_answers_over(self):
        manager = self.employee_with_user('interview_line_manager')
        self.employee.parent_id = manager
        interview = self.Appraisal.with_user(manager.user_id).create({
            'employee_id': self.employee.id,
            'manager_id': manager.id,
            'appraisal_type': 'professional',
            'interview_date': date(2026, 12, 10),
        })
        self.assertTrue(self.previous.with_user(manager.user_id).has_access('read'))

        interview.action_prefill()

        self.assertEqual(interview.desired_job, 'Stay in the same job')
        self.assertEqual(interview.training_need_ids.mapped('name'), ['Formal methods', 'Public speaking'])

    def test_answers_are_not_given_to_a_user_who_cannot_read_the_previous_interview(self):
        self.previous.manager_id = self.employee_with_user('interview_former_manager')
        manager = self.employee_with_user('interview_new_manager')
        interview = self.Appraisal.with_user(manager.user_id).create({
            'employee_id': self.employee.id,
            'manager_id': manager.id,
            'appraisal_type': 'professional',
            'interview_date': date(2026, 12, 10),
        })
        self.assertFalse(self.previous.with_user(manager.user_id).has_access('read'))

        with self.assertRaises(AccessError):
            interview.action_prefill()

        self.assertFalse(interview.desired_job)
        self.assertFalse(interview.training_need_ids)
