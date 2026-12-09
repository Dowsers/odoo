# -*- coding: utf-8 -*-
import base64
import io
from datetime import datetime

from lxml import etree
from PIL import Image

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, TransactionCase, new_test_user, tagged

from .test_document import pdf_text


def signature(colour=(0, 0, 0, 255)):
    """A small drawing, as the signature widget stores it."""
    image = Image.new('RGBA', (40, 12), (0, 0, 0, 0))
    for x in range(5, 35):
        image.putpixel((x, 6), colour)
    buffer = io.BytesIO()
    image.save(buffer, 'PNG')
    return base64.b64encode(buffer.getvalue())


@tagged('post_install', '-at_install')
class TestAppraisalSignature(TransactionCase):
    """A signature says who agreed to what. Each person signs their own box, from their own account;
    the interview records who signed and when; what is signed can no longer be changed, and a
    completed interview is closed for good."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        def employee(login, **values):
            user = new_test_user(cls.env, login=login, groups='base.group_user')
            return cls.env['hr.employee'].create({'name': login, 'user_id': user.id, **values})

        cls.manager = employee('signature_manager')
        cls.evaluator = employee('signature_evaluator')
        # The manager of the employee in the company can modify the interview without being named
        # on it: no box is theirs.
        cls.line_manager = employee('signature_line_manager')
        cls.employee = employee('signature_employee', parent_id=cls.line_manager.id)
        cls.Appraisal = cls.env['hr.appraisal.custom']

    def interview(self, **values):
        return self.Appraisal.create({
            'employee_id': self.employee.id,
            'manager_id': self.manager.id,
            'evaluator_id': self.evaluator.id,
            'state': 'pending_signature',
            'strengths': 'Rigour',
            'objective_future_ids': [(0, 0, {'name': 'Lead a project', 'objective_type': 'future'})],
            **values,
        })

    def sign(self, interview, person, box):
        interview.with_user(person.user_id).write({box + '_signature': signature()})

    def signed_by_both(self):
        interview = self.interview()
        self.sign(interview, self.manager, 'evaluator')
        self.sign(interview, self.employee, 'employee')
        return interview

    # Who signs

    def test_employee_signs_their_box(self):
        interview = self.interview()

        interview.with_user(self.employee.user_id).write({
            'employee_acknowledgment': 'without_reservation',
            'employee_signature': signature(),
        })

        self.assertTrue(interview.employee_signature)
        self.assertEqual(interview.employee_signed_by, self.employee.user_id)
        self.assertLessEqual(abs((interview.employee_signed_on - fields.Datetime.now()).total_seconds()), 60)
        self.assertEqual(interview.employee_date, fields.Date.context_today(interview),
                         "the date of the signature is filled in when it is left empty")
        self.assertFalse(interview.evaluator_signed_by)
        self.assertFalse(interview.evaluator_signed_on)

    def test_manager_or_evaluator_signs_the_other_box(self):
        for person in (self.manager, self.evaluator):
            with self.subTest(person=person.name):
                interview = self.interview(evaluator_date='2026-12-01')

                self.sign(interview, person, 'evaluator')

                self.assertEqual(interview.evaluator_signed_by, person.user_id)
                self.assertTrue(interview.evaluator_signed_on)
                self.assertEqual(str(interview.evaluator_date), '2026-12-01', "a date already given is kept")

    def test_nobody_signs_for_someone_else(self):
        interview = self.interview()

        for person, box in ((self.manager, 'employee'), (self.evaluator, 'employee'),
                            (self.line_manager, 'employee'), (self.employee, 'evaluator'),
                            (self.line_manager, 'evaluator')):
            with self.subTest(person=person.name, box=box), self.assertRaises(AccessError):
                self.sign(interview, person, box)

        self.assertFalse(interview.employee_signature)
        self.assertFalse(interview.evaluator_signature)
        self.assertFalse(interview.employee_signed_by)

    def test_interview_is_not_created_signed_for_someone_else(self):
        values = {'employee_id': self.employee.id, 'manager_id': self.manager.id}

        with self.assertRaises(AccessError):
            self.Appraisal.with_user(self.manager.user_id).create({**values, 'employee_signature': signature()})

        interview = self.Appraisal.with_user(self.manager.user_id).create({
            **values, 'evaluator_signature': signature(),
        })
        self.assertEqual(interview.evaluator_signed_by, self.manager.user_id)
        self.assertTrue(interview.evaluator_signed_on)

    def test_who_signed_is_recorded_by_the_server_only(self):
        interview = self.interview()
        own = interview.with_user(self.employee.user_id)

        with self.assertRaises(UserError):
            own.write({'employee_signed_by': self.manager.user_id.id})
        with self.assertRaises(UserError):
            own.write({'evaluator_signed_on': '2026-01-01 10:00:00'})
        with self.assertRaises(UserError):
            self.Appraisal.with_user(self.manager.user_id).create({
                'employee_id': self.employee.id, 'manager_id': self.manager.id,
                'employee_signed_by': self.employee.user_id.id,
            })

        self.assertFalse(interview.employee_signed_by)
        self.assertFalse(interview.evaluator_signed_on)

    def test_people_see_which_box_is_theirs(self):
        interview = self.interview()

        expected = {
            self.employee: (True, False),
            self.manager: (False, True),
            self.evaluator: (False, True),
            self.line_manager: (False, False),
        }
        for person, (as_employee, as_evaluator) in expected.items():
            with self.subTest(person=person.name):
                own = interview.with_user(person.user_id)
                self.assertEqual(own.can_sign_as_employee, as_employee)
                self.assertEqual(own.can_sign_as_evaluator, as_evaluator)

    def test_employee_without_account_cannot_be_signed_for(self):
        outsider = self.env['hr.employee'].create({'name': 'signature_no_account'})
        interview = self.interview(employee_id=outsider.id)

        with self.assertRaises(AccessError):
            self.sign(interview, self.manager, 'employee')
        self.assertFalse(interview.with_user(self.manager.user_id).can_sign_as_employee)

    # What a signature covers

    def test_signature_freezes_the_content(self):
        interview = self.interview()
        self.sign(interview, self.employee, 'employee')
        line = interview.objective_future_ids
        Objective = self.env['hr.appraisal.objective']

        for person in (self.manager, self.employee, self.line_manager):
            own = interview.with_user(person.user_id)
            with self.subTest(person=person.name):
                with self.assertRaises(UserError):
                    own.write({'strengths': 'Something else'})
                with self.assertRaises(UserError):
                    own.write({'employee_id': self.manager.id})
                with self.assertRaises(UserError):
                    own.write({'objective_future_ids': [(1, line.id, {'name': 'Another objective'})]})
                with self.assertRaises(UserError):
                    line.with_user(person.user_id).write({'name': 'Another objective'})
                with self.assertRaises(UserError):
                    Objective.with_user(person.user_id).create({
                        'appraisal_id': interview.id, 'name': 'One more', 'objective_type': 'future',
                    })
        with self.assertRaises(UserError):
            line.with_user(self.manager.user_id).unlink()

        self.assertEqual(interview.strengths, 'Rigour')
        self.assertEqual(interview.employee_id, self.employee)
        self.assertEqual(interview.objective_future_ids.mapped('name'), ['Lead a project'])

    def test_other_box_and_workflow_stay_open_after_a_signature(self):
        interview = self.interview()
        self.sign(interview, self.employee, 'employee')
        manager = interview.with_user(self.manager.user_id)

        manager.write({'evaluator_acknowledgment': 'acknowledged', 'evaluator_signature': signature()})
        manager.message_post(body='Signed during the meeting.')
        manager.action_done()

        self.assertEqual(interview.evaluator_signed_by, self.manager.user_id)
        self.assertEqual(interview.state, 'done')
        self.assertTrue(interview.date_close)

    def test_last_fields_and_signature_are_saved_together(self):
        interview = self.interview()

        interview.with_user(self.manager.user_id).write({
            'strengths': 'Rigour and autonomy',
            'objective_future_ids': [(0, 0, {'name': 'Train a newcomer', 'objective_type': 'future'})],
            'evaluator_acknowledgment': 'acknowledged',
            'evaluator_signature': signature(),
        })

        self.assertEqual(interview.strengths, 'Rigour and autonomy')
        self.assertEqual(len(interview.objective_future_ids), 2)
        self.assertEqual(interview.evaluator_signed_by, self.manager.user_id)

    def test_signed_box_is_frozen(self):
        interview = self.interview()
        interview.with_user(self.manager.user_id).write({'employee_comment': 'Filled in during the meeting'})
        own = interview.with_user(self.employee.user_id)
        own.write({'employee_acknowledgment': 'without_reservation', 'employee_signature': signature()})
        first = interview.employee_signed_on

        with self.assertRaises(UserError):
            interview.with_user(self.manager.user_id).write({'employee_comment': 'Rewritten'})
        with self.assertRaises(UserError):
            interview.with_user(self.manager.user_id).write({'employee_acknowledgment': 'with_reservation'})
        with self.assertRaises(UserError):
            own.write({'employee_acknowledgment': 'with_reservation'})
        self.assertEqual(interview.employee_acknowledgment, 'without_reservation')
        self.assertEqual(interview.employee_comment, 'Filled in during the meeting')

        # Signing again is how the author changes their statement.
        own.write({'employee_acknowledgment': 'with_reservation', 'employee_signature': signature((0, 0, 90, 255))})
        self.assertEqual(interview.employee_acknowledgment, 'with_reservation')
        self.assertGreaterEqual(interview.employee_signed_on, first)

    def test_only_the_author_removes_a_signature(self):
        interview = self.interview()
        self.sign(interview, self.employee, 'employee')

        for person in (self.manager, self.line_manager):
            with self.subTest(person=person.name):
                with self.assertRaises(AccessError):
                    interview.with_user(person.user_id).write({'employee_signature': False})
                with self.assertRaises(AccessError):
                    interview.with_user(person.user_id).action_remove_employee_signature()
        self.assertTrue(interview.employee_signature)

        interview.with_user(self.employee.user_id).action_remove_employee_signature()

        self.assertFalse(interview.employee_signature)
        self.assertFalse(interview.employee_signed_by)
        self.assertFalse(interview.employee_signed_on)
        interview.with_user(self.manager.user_id).write({'strengths': 'Corrected'})
        self.assertEqual(interview.strengths, 'Corrected')

    def test_signing_and_removing_are_logged(self):
        interview = self.interview()
        own = interview.with_user(self.employee.user_id)
        before = interview.message_ids

        own.write({'employee_signature': signature()})
        signed = interview.message_ids - before
        own.action_remove_employee_signature()
        removed = interview.message_ids - before - signed

        for message in (signed, removed):
            self.assertEqual(len(message), 1)
            self.assertEqual(message.author_id, self.employee.user_id.partner_id)
            self.assertIn(self.employee.user_id.name, message.body)
        self.assertIn('signed as the employee', signed.body)
        self.assertIn('removed the signature of the employee', removed.body)

    def test_signature_file_is_changed_through_the_interview_only(self):
        interview = self.interview()
        self.sign(interview, self.employee, 'employee')
        stored = interview.employee_signature
        Attachment = self.env['ir.attachment']
        attachment = Attachment.sudo().search([
            ('res_model', '=', 'hr.appraisal.custom'), ('res_id', '=', interview.id),
            ('res_field', '=', 'employee_signature'),
        ])
        self.assertEqual(len(attachment), 1)

        for person in (self.manager, self.line_manager, self.employee):
            own = attachment.with_user(person.user_id)
            with self.subTest(person=person.name):
                with self.assertRaises(AccessError):
                    own.write({'datas': signature((200, 0, 0, 255))})
                with self.assertRaises(AccessError):
                    own.unlink()
                with self.assertRaises(AccessError):
                    Attachment.with_user(person.user_id).create({
                        'name': 'evaluator_signature', 'res_model': 'hr.appraisal.custom', 'res_id': interview.id,
                        'res_field': 'evaluator_signature', 'datas': signature(),
                    })

        interview.invalidate_recordset()
        self.assertEqual(interview.employee_signature, stored)
        self.assertFalse(interview.evaluator_signature)

    # Completed interview

    def test_completed_interview_is_closed(self):
        interview = self.signed_by_both()
        interview.with_user(self.manager.user_id).action_done()
        line = interview.objective_future_ids

        for person in (self.manager, self.employee, self.line_manager):
            own = interview.with_user(person.user_id)
            with self.subTest(person=person.name):
                for values in ({'strengths': 'Something else'}, {'employee_comment': 'Later thought'},
                               {'evaluator_acknowledgment': 'acknowledged'}, {'date_close': '2020-01-01'},
                               {'employee_signature': signature()}, {'employee_signature': False},
                               {'evaluator_signature': False}):
                    with self.assertRaises(UserError):
                        own.write(values)
                with self.assertRaises(UserError):
                    own.action_remove_employee_signature()
                with self.assertRaises(UserError):
                    own.action_remove_evaluator_signature()
                with self.assertRaises(UserError):
                    own.action_done()
                with self.assertRaises(UserError):
                    line.with_user(person.user_id).write({'name': 'Another objective'})
                for leave in (own.action_reset_to_draft, own.action_cancel, own.action_start,
                              lambda: own.write({'state': 'draft'})):
                    with self.assertRaises(UserError):
                        leave()
        for person in (self.employee, self.line_manager):
            with self.subTest(person=person.name), self.assertRaises(AccessError):
                interview.with_user(person.user_id).action_reopen()

        self.assertEqual(interview.state, 'done')
        self.assertEqual(interview.strengths, 'Rigour')
        self.assertTrue(interview.employee_signature and interview.evaluator_signature)
        interview.with_user(self.manager.user_id).message_post(body='Sent to human resources.')

    def test_interview_completed_without_signature_is_closed_too(self):
        interview = self.interview()
        interview.with_user(self.manager.user_id).action_done()

        with self.assertRaises(UserError):
            interview.with_user(self.manager.user_id).write({'strengths': 'Something else'})
        with self.assertRaises(UserError):
            self.sign(interview, self.employee, 'employee')

    def test_manager_or_evaluator_reopens_a_completed_interview(self):
        for person in (self.manager, self.evaluator):
            with self.subTest(person=person.name):
                interview = self.signed_by_both()
                interview.with_user(self.manager.user_id).action_done()

                interview.with_user(person.user_id).action_reopen()

                self.assertEqual(interview.state, 'pending_signature')
                self.assertTrue(interview.employee_signature and interview.evaluator_signature,
                                "reopening does not remove the signatures")
                interview.with_user(self.manager.user_id).action_remove_evaluator_signature()
                with self.assertRaises(UserError):
                    interview.with_user(self.manager.user_id).write({'strengths': 'Corrected'})

                interview.with_user(self.employee.user_id).action_remove_employee_signature()
                interview.with_user(self.manager.user_id).write({'strengths': 'Corrected'})
                self.assertEqual(interview.strengths, 'Corrected')

    def test_interview_completed_too_early_is_reopened_and_signed(self):
        interview = self.interview()
        self.sign(interview, self.manager, 'evaluator')
        interview.with_user(self.manager.user_id).action_done()

        interview.with_user(self.manager.user_id).action_reopen()
        self.sign(interview, self.employee, 'employee')
        interview.with_user(self.manager.user_id).action_done()

        self.assertEqual(interview.state, 'done')
        self.assertEqual(interview.employee_signed_by, self.employee.user_id)

    # Copies and imports

    def test_copy_of_an_interview_is_neither_signed_nor_completed(self):
        interview = self.signed_by_both()
        interview.write({'employee_acknowledgment': 'without_reservation', 'employee_comment': 'Agreed'})
        interview.with_user(self.manager.user_id).action_done()

        copy = interview.copy()

        self.assertEqual(copy.state, 'draft')
        for name in ('employee_signature', 'evaluator_signature', 'employee_signed_by', 'evaluator_signed_by',
                     'employee_signed_on', 'evaluator_signed_on', 'employee_acknowledgment', 'employee_comment',
                     'employee_date', 'evaluator_date'):
            self.assertFalse(copy[name], name)

    def test_import_by_the_system_is_not_restricted(self):
        signed_on = datetime(2025, 12, 15, 9, 30)

        interview = self.interview(
            state='done', employee_signature=signature(), employee_signed_by=self.employee.user_id.id,
            employee_signed_on=signed_on, employee_date='2025-12-15',
        )
        interview.write({'strengths': 'Corrected by an import'})

        self.assertEqual(interview.employee_signed_by, self.employee.user_id)
        self.assertEqual(interview.employee_signed_on, signed_on)
        self.assertEqual(str(interview.employee_date), '2025-12-15')
        self.assertEqual(interview.strengths, 'Corrected by an import')
        self.assertTrue(interview.objective_future_ids, "an interview created signed still gets its lines")

    # Form and document

    def test_form_shows_signed_content_as_read_only(self):
        arch = etree.fromstring(self.Appraisal.get_view(view_type='form')['arch'])
        lock = "state == 'done' or employee_signed_on or evaluator_signed_on"
        content = self.Appraisal._signed_content_fields()
        fields_of_the_form = {
            node.get('name'): node.get('readonly') or '' for node in arch.xpath('//field[not(ancestor::field)]')
        }

        for name in ('strengths', 'employee_id', 'objective_future_ids', 'criteria_ids', 'attachment_ids', 'notes',
                     'desired_job', 'training_need_ids', 'global_performance'):
            self.assertIn(name, content)
            self.assertIn(name, fields_of_the_form)
        for name in ('state', 'date_close', 'employee_signature', 'employee_comment', 'employee_signed_on',
                     'name', 'overall_score', 'message_ids', 'activity_ids', 'can_sign_as_employee'):
            self.assertNotIn(name, content)
        for name, readonly in fields_of_the_form.items():
            if name in content:
                self.assertIn(lock, readonly, "%s can still be edited in the form of a signed interview" % name)
        self.assertEqual(fields_of_the_form['appraisal_type'], "(state != 'draft') or " + lock)
        for box in ('employee', 'evaluator'):
            for name in ('acknowledgment', 'comment', 'date'):
                self.assertEqual(fields_of_the_form['%s_%s' % (box, name)], "state == 'done' or %s_signed_on" % box)
            self.assertEqual(fields_of_the_form[box + '_signature'], "state == 'done' or not can_sign_as_%s" % box)

    def test_form_of_a_signed_interview_refuses_changes(self):
        interview = self.interview()
        with Form(interview.with_user(self.manager.user_id)) as form:
            form.strengths = 'Rigour and autonomy'
            form.employee_comment = 'Filled in during the meeting'
        self.sign(interview, self.employee, 'employee')

        form = Form(interview.with_user(self.manager.user_id))
        with self.assertRaises(AssertionError):
            form.strengths = 'Something else'
        with self.assertRaises(AssertionError):
            form.employee_comment = 'Rewritten'
        form.evaluator_comment = 'Read with the employee'
        form.save()

        self.assertEqual(interview.strengths, 'Rigour and autonomy')
        self.assertEqual(interview.evaluator_comment, 'Read with the employee')

    def test_document_names_who_signed(self):
        interview = self.interview()
        self.sign(interview, self.employee, 'employee')
        interview.with_user(self.manager.user_id).action_done()

        (kind, parties), = interview._document_acknowledgment()
        evaluator, employee = parties

        self.assertEqual(kind, 'signatures')
        self.assertEqual(evaluator['note'], 'Not signed')
        self.assertIn('Signed by %s on ' % self.employee.user_id.name, employee['note'])
        self.assertIn(str(interview.employee_signed_on.year), employee['note'])
        text = ' '.join(pdf_text(interview._render_document()))
        self.assertIn('Not signed', text)
        self.assertIn('Signed by %s' % self.employee.user_id.name, text)

    def test_document_in_french_names_who_signed(self):
        self.env['res.lang']._activate_lang('fr_FR')
        self.env.ref('base.module_hr_appraisal_custom')._update_translations('fr_FR', overwrite=True)
        interview = self.interview()
        self.sign(interview, self.employee, 'employee')

        (_kind, (evaluator, employee)), = interview.with_context(lang='fr_FR')._document_acknowledgment()

        self.assertEqual(evaluator['note'], 'Non signé')
        self.assertIn('Signé par %s le ' % self.employee.user_id.name, employee['note'])
