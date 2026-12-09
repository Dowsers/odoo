# -*- coding: utf-8 -*-
import base64
import re

from odoo import _, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_date, format_datetime, formatLang

from ..report.appraisal_pdf import render_document

FORBIDDEN_IN_FILE_NAMES = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


# The document of a completed interview: what the form holds, section by section, for the people
# who can read the interview. The labels are those of the fields, so the document and the form
# always name things the same way. (A comment, not a docstring: Odoo stores the docstring of the
# last class of a model as the description of the model.)
class HrAppraisalCustom(models.Model):
    _inherit = 'hr.appraisal.custom'

    def action_download_document(self):
        """Button of the form: download the completed interview as a PDF document."""
        self._check_document_available()
        return {
            'type': 'ir.actions.act_url',
            'url': '/hr_appraisal_custom/document/%d' % self.id,
            'target': 'download',
        }

    def _check_document_available(self):
        self.ensure_one()
        self.check_access('read')
        if self.state != 'done':
            raise UserError(_("The document can be downloaded once the interview is completed."))

    def _render_document(self):
        """Return the PDF document of the interview, as bytes."""
        return render_document(self._document())

    def _document_filename(self):
        self.ensure_one()
        name = '%s - %s' % (self._document_title(), self.employee_id.sudo().name or '')
        return FORBIDDEN_IN_FILE_NAMES.sub(' ', name).strip(' -') + '.pdf'

    def _document_title(self):
        first_date = self.interview_date or self.date_open or self.date_close
        year = self.appraisal_year or (first_date and str(first_date.year)) or ''
        return ' '.join(part for part in (self._document_text(self, 'appraisal_type'), year) if part)

    def _document(self):
        """Describe the document for the renderer (see ``report/appraisal_pdf.py``)."""
        self._check_document_available()
        company = (self.company_id or self.env.company).sudo()
        cover_lines = []
        if self.interview_date:
            cover_lines.append(_("Interview of %(date)s", date=format_date(self.env, self.interview_date)))
        if self.date_close:
            cover_lines.append(_("Completed on %(date)s", date=format_date(self.env, self.date_close)))
        return {
            'title': self._document_title(),
            'subject': self.employee_id.sudo().name or '',
            'cover_lines': cover_lines,
            'confidentiality': [_("Strictly confidential"), _("Distribution prohibited")],
            'footer': _("Strictly confidential. © %(company)s. Distribution prohibited.", company=company.name),
            'company': company.name,
            'logo': base64.b64decode(company.logo) if company.logo else None,
            'sections': self._document_sections(),
        }

    # ------------------------------------------------------------------
    # Values and labels
    # ------------------------------------------------------------------

    def _document_label(self, record, name):
        return record._fields[name]._description_string(self.env)

    def _document_text(self, record, name):
        """The value of a field as the document prints it; an empty string when it has none."""
        field = record._fields[name]
        value = record[name]
        if not value:
            return ''
        if field.type == 'boolean':
            return _("Yes")
        if field.type == 'selection':
            return dict(field._description_selection(self.env)).get(value, value)
        if field.type == 'date':
            return format_date(self.env, value)
        if field.type == 'float':
            return formatLang(self.env, value, digits=2)
        if field.type == 'many2one':
            # The form shows these names to whoever reads the interview.
            return value.sudo().display_name or ''
        return str(value).strip()

    def _document_rows(self, record, names):
        """The labelled values of the fields that have one."""
        rows = [(self._document_label(record, name), self._document_text(record, name)) for name in names]
        return [row for row in rows if row[1]]

    def _document_fields(self, title, names):
        rows = self._document_rows(self, names)
        return [('fields', title, rows)] if rows else []

    def _document_table(self, title, records, names):
        if not records:
            return []
        headings = [self._document_label(records, name) for name in names]
        return [('table', title, headings, [
            [self._document_text(record, name) for name in names] for record in records
        ])]

    # ------------------------------------------------------------------
    # Sections
    # ------------------------------------------------------------------

    def _document_sections(self):
        """The sections of the document, in the order of the form: the tabs of the type of the
        interview, then the notes, the attachments and the acknowledgment."""
        self.ensure_one()
        sections = [(_("Interview Details"), self._document_details(), True)]
        if self.appraisal_type == 'professional':
            sections += [
                (_("Career Development"), self._document_career(), True),
                (_("Training"), self._document_training(), True),
                (_("Values and CSR"), self._document_values(), True),
            ]
        else:
            sections += [
                (_("Past Objectives"), self._document_objectives(
                    self.objective_past_ids, ['success_conditions', 'deadline', 'achievement', 'manager_comment']), True),
                (_("Future Objectives"), self._document_objectives(
                    self.objective_future_ids, ['success_conditions', 'deadline']), True),
                (_("Competencies"), self._document_competencies(), True),
                (_("Criteria"), self._document_table(None, self.criteria_ids, [
                    'name', 'category', 'self_rating', 'manager_rating', 'weight', 'score']), True),
                (_("Working Conditions"), self._document_working_conditions(), True),
                (_("Goals"), self._document_table(None, self.goal_ids, [
                    'name', 'deadline', 'state', 'progress']), False),
                (_("Overall Performance"), self._document_performance(), True),
            ]
        sections += [
            (_("Notes"), self._document_fields(None, ['interview_notes', 'notes']), False),
            (_("Attachments"), self._document_attachments(), False),
            (_("Acknowledgment"), self._document_acknowledgment(), True),
        ]
        # Translated here: inside the comprehension, the translation would not find the language.
        empty = [('empty', _("Not filled in"))]
        return [
            {'title': title, 'blocks': blocks or empty}
            for title, blocks, always in sections
            if blocks or always
        ]

    def _document_details(self):
        return (
            self._document_fields(None, [
                'appraisal_type', 'appraisal_year', 'interview_date', 'interview_time', 'site', 'is_remote',
                'date_open', 'date_close',
            ])
            + self._document_fields(_("Participants"), [
                'employee_id', 'job_id', 'department_id', 'manager_id', 'evaluator_id', 'evaluator_phone',
            ])
        )

    def _document_objectives(self, objectives, names):
        return [('fields', objective.name, self._document_rows(objective, names)) for objective in objectives]

    def _document_competencies(self):
        blocks = []
        for name in ('technical_competency_ids', 'key_competency_ids', 'soft_skill_competency_ids',
                     'leadership_competency_ids'):
            blocks += self._document_table(self._document_label(self, name), self[name], [
                'name', 'previous_mastery_level', 'mastery_level', 'comment',
            ])
        return blocks

    def _document_working_conditions(self):
        return (
            self._document_fields(_("Workload"), ['workload_remarks', 'workload_notes'])
            + self._document_fields(_("Remuneration"), ['remuneration_remarks', 'remuneration_notes'])
        )

    def _document_performance(self):
        return (
            self._document_fields(None, [
                'global_performance', 'overall_rating', 'overall_score', 'global_performance_comment',
                'global_performance_notes',
            ])
            + self._document_fields(_("Strengths & Areas for Improvement"), ['strengths', 'areas_improvement'])
            + self._document_fields(_("Assessment"), [
                'self_assessment', 'employee_feedback', 'manager_assessment', 'manager_feedback',
            ])
        )

    def _document_career(self):
        return (
            self._document_fields(_("Desired Job"), ['desired_job', 'desired_job_notes'])
            + self._document_fields(_("Mobility"), ['mobility_long', 'mobility_short', 'mobility_notes'])
            + self._document_fields(_("Career Ambitions"), ['career_preferences', 'career_ambitions', 'career_notes'])
        )

    def _document_training(self):
        return (
            self._document_table(self._document_label(self, 'training_need_ids'), self.training_need_ids, [
                'name', 'details', 'category', 'priority', 'notes',
            ])
            + self._document_fields(_("Additional Information on Skills Development"), [
                'training_scheme', 'training_scheme_notes',
            ])
            + self._document_fields(_("Evaluation of the Training Completed"), [
                'training_progress', 'training_usable', 'training_relevant', 'training_evaluation_notes',
            ])
        )

    def _document_values(self):
        return (
            self._document_fields(_("Values"), ['values_awareness', 'values_notes'])
            + self._document_fields(_("Ethics, CSR and Compliance"), ['csr_awareness', 'csr_notes'])
        )

    def _document_attachments(self):
        rows = []
        # The form lists these files to whoever reads the interview; the document only names them.
        names = self.attachment_ids.sudo().mapped('name')
        if names:
            rows.append((self._document_label(self, 'attachment_ids'), '\n'.join(names)))
        rows += self._document_rows(self, ['attachment_notes'])
        return [('fields', None, rows)] if rows else []

    def _document_acknowledgment(self):
        def party(title, prefix):
            signature = self[prefix + '_signature']
            return {
                'title': title,
                'rows': self._document_rows(self, [prefix + '_acknowledgment', prefix + '_comment', prefix + '_date']),
                'signature': base64.b64decode(signature) if signature else None,
                'note': self._document_signature_note(prefix),
            }
        return [('signatures', [party(_("Manager / Evaluator"), 'evaluator'), party(_("Employee"), 'employee')])]

    def _document_signature_note(self, prefix):
        """The line under a signature: who signed and when, as the system recorded it. Nothing for
        a signature that was imported without this record."""
        if not self[prefix + '_signature']:
            return _("Not signed")
        signed_by, signed_on = self[prefix + '_signed_by'], self[prefix + '_signed_on']
        if not (signed_by and signed_on):
            return None
        timezone = self.env.context.get('tz') or self.env.user.tz or 'UTC'
        return _(
            "Signed by %(name)s on %(date)s (%(timezone)s)",
            name=signed_by.sudo().name,
            date=format_datetime(self.env, signed_on, tz=timezone, dt_format='medium'),
            timezone=timezone,
        )
