# -*- coding: utf-8 -*-
from lxml import etree

from odoo.tests import TransactionCase, tagged

ANNUAL_PAGES = (
    'objectives',
    'competencies',
    'criteria',
    'working_conditions',
    'overall_performance',
)
PROFESSIONAL_PAGES = (
    'career',
    'training',
    'values_csr',
)
COMMON_PAGES = (
    'attachments',
    'notes',
    'acknowledgment',
)


@tagged('post_install', '-at_install')
class TestAppraisalTypes(TransactionCase):
    """There are two kinds of interviews: the annual appraisal (objectives, competencies, working
    conditions, overall performance) and the professional interview (career development, training,
    values). They share the same model and the same form, which shows the pages of the kind."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Appraisal = cls.env['hr.appraisal.custom']
        cls.employee = cls.env['hr.employee'].create({'name': 'Type Employee'})

    def test_two_types_and_annual_by_default(self):
        field = self.Appraisal._fields['appraisal_type']

        self.assertEqual([key for key, _label in field.selection], ['annual', 'professional'])
        self.assertEqual(self.Appraisal.create({'employee_id': self.employee.id}).appraisal_type, 'annual')

    def test_wizard_creates_the_requested_type(self):
        wizard = self.env['hr.appraisal.request.wizard'].create({
            'employee_ids': [(6, 0, self.employee.ids)],
            'appraisal_type': 'professional',
        })
        wizard.action_request_appraisal()

        appraisal = self.Appraisal.search([('employee_id', '=', self.employee.id)])
        self.assertEqual(len(appraisal), 1)
        self.assertEqual(appraisal.appraisal_type, 'professional')

    def test_form_pages_follow_the_type(self):
        arch = etree.fromstring(self.Appraisal.get_view(view_type='form')['arch'])
        pages = {page.get('name'): page.get('invisible') for page in arch.xpath('//notebook/page')}

        for name in ANNUAL_PAGES:
            with self.subTest(page=name):
                self.assertEqual(pages.get(name), "appraisal_type != 'annual'")
        for name in PROFESSIONAL_PAGES:
            with self.subTest(page=name):
                self.assertEqual(pages.get(name), "appraisal_type != 'professional'")
        for name in COMMON_PAGES:
            with self.subTest(page=name):
                self.assertIn(name, pages)
                self.assertFalse(pages[name], "this page is shown for both kinds of interviews")

    def test_carry_over_button_follows_the_type(self):
        """An annual appraisal always has something to bring in (criteria of its template,
        objectives and competencies of the previous appraisal); a professional interview only has
        the answers of a previous interview."""
        arch = etree.fromstring(self.Appraisal.get_view(view_type='form')['arch'])
        button, = arch.xpath("//header/button[@name='action_prefill']")

        self.assertEqual(
            button.get('invisible'),
            "state not in ['draft', 'in_progress'] or (appraisal_type == 'professional' and not previous_appraisal_id)",
        )
        self.assertTrue(arch.xpath("//field[@name='previous_appraisal_id']"), "the button depends on this field")

    def test_form_shows_the_lines_of_an_annual_appraisal(self):
        arch = etree.fromstring(self.Appraisal.get_view(view_type='form')['arch'])
        for page, field in (
            ('objectives', 'objective_past_ids'),
            ('objectives', 'objective_future_ids'),
            ('competencies', 'technical_competency_ids'),
            ('competencies', 'key_competency_ids'),
            ('criteria', 'criteria_ids'),
            ('overall_performance', 'global_performance'),
            ('overall_performance', 'strengths'),
            ('overall_performance', 'manager_assessment'),
        ):
            with self.subTest(page=page):
                self.assertTrue(arch.xpath("//page[@name='%s']//field[@name='%s']" % (page, field)))

    def test_lines_get_the_type_of_their_list(self):
        appraisal = self.Appraisal.create({
            'employee_id': self.employee.id,
            'objective_past_ids': [(0, 0, {'name': 'Past'})],
            'objective_future_ids': [(0, 0, {'name': 'Future'})],
            'key_competency_ids': [(0, 0, {'name': 'Key'})],
            'technical_competency_ids': [(0, 0, {'name': 'Technical'})],
        })

        self.assertEqual(appraisal.objective_past_ids.mapped('name'), ['Past'])
        self.assertEqual(appraisal.objective_future_ids.mapped('name'), ['Future'])
        self.assertEqual(appraisal.key_competency_ids.mapped('name'), ['Key'])
        self.assertEqual(appraisal.technical_competency_ids.mapped('name'), ['Technical'])
        self.assertEqual(appraisal.key_competency_ids.competency_type, 'key')

    def test_professional_interview_content(self):
        appraisal = self.Appraisal.create({
            'employee_id': self.employee.id,
            'appraisal_type': 'professional',
            'desired_job': 'Stay in the same job',
            'mobility_long': 'no',
            'mobility_short': 'yes',
            'career_ambitions': 'Lead a team',
            'training_need_ids': [(0, 0, {'name': 'Formal methods', 'priority': '1'})],
            'values_awareness': 'yes',
            'csr_awareness': 'yes',
            'training_progress': 'Yes',
            'employee_acknowledgment': 'without_reservation',
        })

        self.assertEqual(appraisal.training_need_ids.name, 'Formal methods')
        self.assertEqual(appraisal.training_need_ids.priority, '1')
        self.assertFalse(appraisal.objective_past_ids | appraisal.objective_future_ids)
        self.assertFalse(appraisal.competency_ids)

    def test_objective_achievement_and_competency_level_are_choices(self):
        objective = self.env['hr.appraisal.objective']._fields['achievement']
        level = self.env['hr.appraisal.competency']._fields['mastery_level']

        self.assertEqual(objective.type, 'selection')
        self.assertEqual({key for key, _label in objective.selection},
                         {'exceeded', 'met', 'partially_met', 'not_met', 'na'})
        self.assertEqual([key for key, _label in level.selection],
                         ['not_applicable', 'in_progress', 'acquired', 'expert'])
