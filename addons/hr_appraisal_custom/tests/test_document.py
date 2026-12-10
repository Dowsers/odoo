# -*- coding: utf-8 -*-
import base64
import io
from datetime import date

from lxml import etree
from PIL import Image

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged
from odoo.tools.pdf import PdfFileReader


def employee_with_user(env, login, **values):
    user = new_test_user(env, login=login, groups='base.group_user')
    return env['hr.employee'].create({'name': login, 'user_id': user.id, **values})


def signature():
    """A drawn signature, as the signature widget stores it: a PNG with a transparent background."""
    image = Image.new('RGBA', (120, 40), (0, 0, 0, 0))
    for x in range(10, 110):
        image.putpixel((x, 20 + (x % 7) - 3), (0, 0, 0, 255))
    buffer = io.BytesIO()
    image.save(buffer, 'PNG')
    return base64.b64encode(buffer.getvalue())


def annual_values(employee, manager):
    return {
        'employee_id': employee.id,
        'manager_id': manager.id,
        'evaluator_id': manager.id,
        'appraisal_type': 'annual',
        'appraisal_year': '2026',
        'interview_date': date(2026, 12, 10),
        'interview_time': '14h00',
        'site': 'Head office',
        'is_remote': True,
        'objective_past_ids': [(0, 0, {
            'objective_type': 'past',
            'name': 'Ship the reporting tool',
            'success_conditions': 'Used by two teams',
            'deadline': date(2026, 12, 31),
            'achievement': 'met',
            'manager_comment': 'Delivered in October',
        })],
        'objective_future_ids': [(0, 0, {
            'objective_type': 'future',
            'name': 'Mentor a newcomer',
            'success_conditions': 'One newcomer autonomous',
            'deadline': date(2027, 12, 31),
        })],
        'technical_competency_ids': [(0, 0, {
            'competency_type': 'technical',
            'name': 'Formal verification',
            'mastery_level': 'acquired',
            'comment': 'Proved the core module',
        })],
        'key_competency_ids': [(0, 0, {
            'competency_type': 'key',
            'name': 'Team work',
            'mastery_level': 'expert',
        })],
        'criteria_ids': [(0, 0, {
            'name': 'Quality of the work',
            'category': 'Results',
            'self_rating': '4',
            'manager_rating': '5',
            'weight': 2.0,
        })],
        'workload_remarks': 'no',
        'remuneration_remarks': 'yes',
        'remuneration_notes': 'Raise asked for next year',
        'overall_rating': '4',
        'global_performance_comment': 'A very good year',
        'strengths': 'Rigour',
        'manager_assessment': 'Reliable and autonomous',
        'notes': 'Held in two sessions',
        'evaluator_acknowledgment': 'acknowledged',
        'evaluator_date': date(2026, 12, 10),
        'evaluator_signature': signature(),
        'employee_acknowledgment': 'without_reservation',
        'employee_date': date(2026, 12, 11),
        'employee_comment': 'Nothing to add',
        'employee_signature': signature(),
        'date_open': date(2026, 12, 10),
        'date_close': date(2026, 12, 11),
        'state': 'done',
    }


def professional_values(employee, manager):
    return {
        'employee_id': employee.id,
        'manager_id': manager.id,
        'appraisal_type': 'professional',
        'appraisal_year': '2026',
        'interview_date': date(2026, 12, 10),
        'desired_job': 'Stay in the same job',
        'mobility_long': 'no',
        'mobility_short': 'yes',
        'career_ambitions': 'Lead a team',
        'training_need_ids': [(0, 0, {
            'name': 'Public speaking',
            'details': 'Two days',
            'category': 'Soft skills',
            'priority': '1',
        })],
        'training_progress': 'One course followed',
        'values_awareness': 'yes',
        'csr_awareness': 'no',
        'csr_notes': 'To be presented',
        'employee_acknowledgment': 'with_reservation',
        'employee_comment': 'See my comment on training',
        'state': 'done',
    }


def texts(sections):
    """Every title, label and value of the sections of a document."""
    found = []
    for section in sections:
        found.append(section['title'])
        for block in section['blocks']:
            kind = block[0]
            if kind == 'fields':
                found.append(block[1])
                found += [text for row in block[2] for text in row]
            elif kind == 'table':
                found.append(block[1])
                found += block[2]
                found += [cell for row in block[3] for cell in row]
            elif kind == 'signatures':
                for party in block[1]:
                    found.append(party['title'])
                    found += [text for row in party['rows'] for text in row]
            else:
                found.append(block[1])
    return [text for text in found if text]


def pdf_text(content):
    reader = PdfFileReader(io.BytesIO(content), strict=False)
    return [' '.join(page.extract_text().split()) for page in reader.pages]


@tagged('post_install', '-at_install')
class TestAppraisalDocument(TransactionCase):
    """Once an interview is completed and signed, the people who can read it download it as a PDF
    document: a cover page, then the sections of the form with their labels."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Appraisal = cls.env['hr.appraisal.custom']
        cls.manager = employee_with_user(cls.env, 'document_manager')
        cls.employee = employee_with_user(cls.env, 'document_employee', parent_id=cls.manager.id)
        cls.colleague = employee_with_user(cls.env, 'document_colleague')
        cls.annual = cls.Appraisal.create(annual_values(cls.employee, cls.manager))
        cls.professional = cls.Appraisal.create(professional_values(cls.employee, cls.manager))

    def test_download_button_shows_on_a_completed_interview(self):
        arch = etree.fromstring(self.Appraisal.get_view(view_type='form')['arch'])
        button, = arch.xpath("//header/button[@name='action_download_document']")
        self.assertEqual(button.get('invisible'), "state != 'done'")

    def test_download_opens_the_document(self):
        action = self.annual.action_download_document()
        self.assertEqual(action['type'], 'ir.actions.act_url')
        self.assertEqual(action['url'], '/hr_appraisal_custom/document/%d' % self.annual.id)
        self.assertEqual(action['target'], 'download')

    def test_document_needs_a_completed_interview(self):
        for state in ('draft', 'in_progress', 'self_assessment', 'manager_assessment', 'pending_signature', 'cancel'):
            with self.subTest(state=state):
                self.annual.state = state
                with self.assertRaises(UserError):
                    self.annual.action_download_document()
                with self.assertRaises(UserError):
                    self.annual._render_document()

    def test_sections_of_an_annual_appraisal(self):
        sections = self.annual._document_sections()
        self.assertEqual([section['title'] for section in sections], [
            'Interview Details',
            'Past Objectives',
            'Future Objectives',
            'Competencies',
            'Criteria',
            'Working Conditions',
            'Overall Performance',
            'Notes',
            'Acknowledgment',
        ])
        found = texts(sections)
        for expected in (
            'document_employee', 'document_manager', 'Annual Appraisal', '2026', 'Head office', '14h00',
            'Ship the reporting tool', 'Used by two teams', 'Met', 'Delivered in October',
            'Mentor a newcomer', 'One newcomer autonomous',
            'Technical Competencies', 'Formal verification', 'Acquired', 'Proved the core module',
            'Key Competencies', 'Team work', 'Expert',
            'Quality of the work', 'Results', '4 - Exceeds Expectations', '5 - Exceptional',
            'Workload', 'Remuneration', 'Raise asked for next year',
            'Exceeds Expectations', '5.00', 'A very good year', 'Rigour', 'Reliable and autonomous',
            'Held in two sessions',
            'Manager / Evaluator', 'Acknowledged', 'Employee', 'Acknowledged without Reservation', 'Nothing to add',
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, found)
        for label in ('Success Conditions', 'Deadline', 'Achievement', 'Mastery Level', 'Manager Rating', 'Strengths',
                      'Overall Rating', 'Criteria Average', 'Global Performance Comment'):
            with self.subTest(label=label):
                self.assertIn(label, found)

    def test_sections_of_a_professional_interview(self):
        sections = self.professional._document_sections()
        self.assertEqual([section['title'] for section in sections], [
            'Interview Details',
            'Career Development',
            'Training',
            'Values and CSR',
            'Acknowledgment',
        ])
        found = texts(sections)
        for expected in (
            'Professional Interview', 'Stay in the same job', 'Lead a team', 'Mobility for a Short Period', 'Yes',
            'Training Needs', 'Public speaking', 'Two days', 'Soft skills', 'Priority 1', 'One course followed',
            'Aware of the CSR Policy', 'No', 'To be presented',
            'Acknowledged with Reservation', 'See my comment on training',
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, found)
        self.assertNotIn('Competencies', found)

    def test_empty_answers_are_left_out(self):
        """A label without an answer is not printed; a section without any answer says so."""
        self.professional.write({'csr_awareness': False, 'csr_notes': False, 'values_awareness': False})
        sections = {section['title']: section for section in self.professional._document_sections()}
        self.assertEqual(sections['Values and CSR']['blocks'], [('empty', 'Not filled in')])
        self.assertNotIn('Desired Job Notes', texts(sections.values()))

    def test_signatures_are_part_of_the_acknowledgment(self):
        block, = [
            block for section in self.annual._document_sections() for block in section['blocks']
            if block[0] == 'signatures'
        ]
        evaluator, employee = block[1]
        self.assertEqual(evaluator['title'], 'Manager / Evaluator')
        self.assertEqual(employee['title'], 'Employee')
        for party in (evaluator, employee):
            self.assertTrue(party['signature'].startswith(b'\x89PNG'))
        self.assertIn(('Employee Signature Date', '12/11/2026'), employee['rows'])

    def test_document_is_a_pdf(self):
        content = self.annual._render_document()
        self.assertTrue(content.startswith(b'%PDF-'))
        pages = pdf_text(content)
        self.assertGreaterEqual(len(pages), 3, "a cover page, then the sections")

        self.assertIn('ANNUAL APPRAISAL 2026', pages[0])
        self.assertIn('DOCUMENT_EMPLOYEE', pages[0])
        self.assertIn('Strictly confidential', pages[0])
        body = ' '.join(pages[1:])
        for expected in ('Interview Details', 'Ship the reporting tool', 'Formal verification', 'Acknowledgment'):
            with self.subTest(expected=expected):
                self.assertIn(expected, body)
        total = len(pages) - 1
        for number, page in enumerate(pages[1:], start=1):
            with self.subTest(page=number):
                self.assertIn('Annual Appraisal 2026', page, "the header names the document")
                self.assertIn('%d / %d' % (number, total), page, "the cover page is not counted")

    def test_document_of_a_professional_interview_is_a_pdf(self):
        pages = pdf_text(self.professional._render_document())
        self.assertIn('PROFESSIONAL INTERVIEW 2026', pages[0])
        self.assertIn('Career Development', ' '.join(pages[1:]))

    def test_long_answers_run_over_several_pages(self):
        """An answer longer than a page must not break the layout."""
        sentence = 'This sentence fills the assessment of the manager with ordinary words. '
        self.annual.write({
            'manager_assessment': '\n'.join([sentence * 12] * 40),
            'technical_competency_ids': [(0, 0, {
                'competency_type': 'technical',
                'name': 'Long comment',
                'mastery_level': 'in_progress',
                'comment': sentence * 90,
            })],
        })
        pages = pdf_text(self.annual._render_document())
        self.assertGreater(len(pages), 8)
        self.assertIn('Long comment', ' '.join(pages))

    def test_document_without_optional_data(self):
        """An interview with nothing but its employee still gives a document."""
        bare = self.Appraisal.create({'employee_id': self.colleague.id, 'state': 'done'})
        self.assertTrue(bare._render_document().startswith(b'%PDF-'))
        self.professional.company_id.logo = False
        self.assertTrue(self.professional._render_document().startswith(b'%PDF-'))

    def test_file_name(self):
        self.assertEqual(self.annual._document_filename(), 'Annual Appraisal 2026 - document_employee.pdf')
        self.assertEqual(self.professional._document_filename(), 'Professional Interview 2026 - document_employee.pdf')

    def test_people_of_the_interview_download_it(self):
        """The employee and the manager read the names of each other in the document, whatever
        their own rights on the employee records."""
        for employee in (self.employee, self.manager):
            with self.subTest(user=employee.name):
                appraisal = self.annual.with_user(employee.user_id)
                self.assertEqual(appraisal.action_download_document()['type'], 'ir.actions.act_url')
                self.assertIn('document_manager', texts(appraisal._document_sections()))
                self.assertTrue(appraisal._render_document().startswith(b'%PDF-'))

    def test_document_is_refused_to_a_user_who_cannot_read_the_interview(self):
        appraisal = self.annual.with_user(self.colleague.user_id)
        with self.assertRaises(AccessError):
            appraisal.action_download_document()
        with self.assertRaises(AccessError):
            appraisal._render_document()

    def test_document_in_french(self):
        self.env['res.lang']._activate_lang('fr_FR')
        self.env.ref('base.module_hr_appraisal_custom')._update_translations('fr_FR', overwrite=True)
        annual = self.annual.with_context(lang='fr_FR')

        sections = annual._document_sections()
        self.assertEqual([section['title'] for section in sections], [
            "Détails de l'entretien",
            "Objectifs de l'année passée",
            "Objectifs de l'année à venir",
            'Compétences',
            'Critères',
            'Conditions de travail',
            'Performance globale',
            'Notes',
            'Accusé de réception',
        ])
        found = texts(sections)
        for expected in ("Entretien d'appréciation", 'Acquise', 'Conditions de réussite et indicateurs de mesure',
                         'Salarié', '10/12/2026'):
            with self.subTest(expected=expected):
                self.assertIn(expected, found)
        self.assertEqual(annual._document_filename(), "Entretien d'appréciation 2026 - document_employee.pdf")

        bare = self.Appraisal.with_context(lang='fr_FR').create({'employee_id': self.colleague.id, 'state': 'done'})
        self.assertIn('Non renseigné', texts(bare._document_sections()))

        pages = pdf_text(annual._render_document())
        self.assertIn("ENTRETIEN D'APPRÉCIATION 2026", pages[0])
        self.assertIn('Strictement confidentiel', pages[0])
        self.assertIn('Diffusion interdite', pages[1])


@tagged('post_install', '-at_install')
class TestAppraisalDocumentRoute(HttpCase):
    """The download button opens an address that serves the document to the people of the interview."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager = employee_with_user(cls.env, 'document_manager')
        cls.employee = employee_with_user(cls.env, 'document_employee', parent_id=cls.manager.id)
        cls.colleague = employee_with_user(cls.env, 'document_colleague')
        cls.annual = cls.env['hr.appraisal.custom'].create(annual_values(cls.employee, cls.manager))

    def url(self, appraisal_id=None):
        return '/hr_appraisal_custom/document/%d' % (appraisal_id or self.annual.id)

    def test_employee_downloads_the_document(self):
        self.authenticate('document_employee', 'document_employee')
        response = self.url_open(self.url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['Content-Type'], 'application/pdf')
        self.assertIn('attachment', response.headers['Content-Disposition'])
        self.assertIn('Annual%20Appraisal%202026%20-%20document_employee.pdf', response.headers['Content-Disposition'])
        self.assertTrue(response.content.startswith(b'%PDF-'))

    def test_interview_in_progress_has_no_document(self):
        self.annual.state = 'pending_signature'
        self.authenticate('document_employee', 'document_employee')
        self.assertEqual(self.url_open(self.url()).status_code, 404)

    def test_unknown_interview_has_no_document(self):
        self.authenticate('document_employee', 'document_employee')
        self.assertEqual(self.url_open(self.url(self.annual.id + 1000)).status_code, 404)

    def test_other_users_are_refused(self):
        self.authenticate('document_colleague', 'document_colleague')
        self.assertEqual(self.url_open(self.url()).status_code, 403)

    def test_visitor_is_sent_to_the_login_page(self):
        response = self.url_open(self.url(), allow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertIn('/web/login', response.headers['Location'])
