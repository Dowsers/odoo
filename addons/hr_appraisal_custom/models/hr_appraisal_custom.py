# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import AccessError
from odoo.fields import Command
from dateutil.relativedelta import relativedelta

APPRAISAL_TYPES = [
    ('annual', 'Annual Appraisal'),
    ('professional', 'Professional Interview'),
]
YES_NO = [
    ('yes', 'Yes'),
    ('no', 'No'),
]
ACKNOWLEDGMENTS = [
    ('pending', 'Pending'),
    ('acknowledged', 'Acknowledged'),
    ('without_reservation', 'Acknowledged without Reservation'),
    ('with_reservation', 'Acknowledged with Reservation'),
]
# What the employee answers during a professional interview. The next interview can start from
# these answers; its date, its notes and its acknowledgment are its own.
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


class HrAppraisalCustom(models.Model):
    _name = 'hr.appraisal.custom'
    _description = 'Employee Appraisal'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_open desc, id desc'

    name = fields.Char(string='Name', compute='_compute_name', store=True)
    display_name = fields.Char(compute='_compute_display_name', store=True)
    employee_id = fields.Many2one('hr.employee', string='Employee', required=True, tracking=True)
    manager_id = fields.Many2one('hr.employee', string='Manager', tracking=True)
    department_id = fields.Many2one('hr.department', string='Department', related='employee_id.department_id', store=True)
    job_id = fields.Many2one('hr.job', string='Job Position', related='employee_id.job_id', store=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    template_id = fields.Many2one('hr.appraisal.template', string='Appraisal Template')
    appraisal_type = fields.Selection(APPRAISAL_TYPES, string='Interview Type', default='annual', required=True,
                                      tracking=True)
    previous_appraisal_id = fields.Many2one(
        'hr.appraisal.custom', string='Previous Interview', compute='_compute_previous_appraisal_id',
        compute_sudo=True,
        help="The last interview of the same type held with this employee before this one. "
             "An annual appraisal takes over the objectives it set for the coming year and its competencies; "
             "a professional interview can take over its answers.")

    state = fields.Selection([
        ('draft', 'Draft'),
        ('in_progress', 'In Progress'),
        ('self_assessment', 'Self Assessment'),
        ('manager_assessment', 'Manager Assessment'),
        ('pending_signature', 'Pending Signature'),
        ('done', 'Done'),
        ('cancel', 'Cancelled'),
    ], string='Status', default='draft', required=True, tracking=True, copy=False)

    date_open = fields.Date(string='Start Date', tracking=True)
    date_close = fields.Date(string='End Date', tracking=True)
    meeting_date = fields.Datetime(string='Meeting Date')
    meeting_id = fields.Many2one('calendar.event', string='Meeting')

    # Assessment fields
    self_assessment = fields.Text(string='Self Assessment')
    employee_feedback = fields.Text(string='Employee Feedback')
    manager_assessment = fields.Text(string='Manager Assessment')
    manager_feedback = fields.Text(string='Manager Feedback')

    strengths = fields.Text(string='Strengths')
    areas_improvement = fields.Text(string='Areas for Improvement')
    notes = fields.Text(string='Notes')

    overall_rating = fields.Selection([
        ('1', 'Unsatisfactory'),
        ('2', 'Needs Improvement'),
        ('3', 'Meets Expectations'),
        ('4', 'Exceeds Expectations'),
        ('5', 'Exceptional'),
    ], string='Overall Rating', tracking=True)

    overall_score = fields.Float(string='Overall Score', compute='_compute_overall_score', store=True)

    # Criteria and goals
    criteria_ids = fields.One2many('hr.appraisal.criteria.line', 'appraisal_id', string='Criteria')
    goal_ids = fields.One2many('hr.appraisal.goal', 'appraisal_id', string='Goals')
    # Each list shows the lines of one type, and gives this type to the lines created in it.
    objective_past_ids = fields.One2many('hr.appraisal.objective', 'appraisal_id', string='Past Objectives',
                                          domain=[('objective_type', '=', 'past')],
                                          context={'default_objective_type': 'past'})
    objective_future_ids = fields.One2many('hr.appraisal.objective', 'appraisal_id', string='Future Objectives',
                                            domain=[('objective_type', '=', 'future')],
                                            context={'default_objective_type': 'future'})
    competency_ids = fields.One2many('hr.appraisal.competency', 'appraisal_id', string='Competencies')
    key_competency_ids = fields.One2many('hr.appraisal.competency', 'appraisal_id', string='Key Competencies',
                                          domain=[('competency_type', '=', 'key')],
                                          context={'default_competency_type': 'key'})
    technical_competency_ids = fields.One2many('hr.appraisal.competency', 'appraisal_id', string='Technical Competencies',
                                                domain=[('competency_type', '=', 'technical')],
                                                context={'default_competency_type': 'technical'})
    soft_skill_competency_ids = fields.One2many('hr.appraisal.competency', 'appraisal_id', string='Soft Skills',
                                                 domain=[('competency_type', '=', 'soft_skill')],
                                                 context={'default_competency_type': 'soft_skill'})
    leadership_competency_ids = fields.One2many('hr.appraisal.competency', 'appraisal_id', string='Leadership',
                                                 domain=[('competency_type', '=', 'leadership')],
                                                 context={'default_competency_type': 'leadership'})

    # Additional fields
    evaluator_id = fields.Many2one('hr.employee', string='Evaluator')
    evaluator_name = fields.Char(string='Evaluator Name')
    evaluator_function = fields.Char(string='Evaluator Function')
    evaluator_phone = fields.Char(string='Evaluator Phone')
    appraisal_year = fields.Char(string='Appraisal Year')
    site = fields.Char(string='Site')
    is_remote = fields.Boolean(string='Remote')

    interview_date = fields.Date(string='Interview Date')
    interview_time = fields.Char(string='Interview Time')
    interview_notes = fields.Text(string='Interview Notes')

    workload_remarks = fields.Selection(YES_NO, string='Workload Remarks')
    workload_notes = fields.Text(string='Workload Notes')

    remuneration_remarks = fields.Selection(YES_NO, string='Remuneration Remarks')
    remuneration_notes = fields.Text(string='Remuneration Notes')

    global_performance = fields.Selection([
        ('unsatisfactory', 'Unsatisfactory'),
        ('below_expectations', 'Below Expectations'),
        ('meets_expectations', 'Meets Expectations'),
        ('above_expectations', 'Above Expectations'),
        ('exceptional', 'Exceptional'),
    ], string='Global Performance')
    global_performance_comment = fields.Text(string='Global Performance Comment')
    global_performance_notes = fields.Text(string='Global Performance Notes')

    # The acknowledgment of an interview is not that of its copy.
    evaluator_acknowledgment = fields.Selection(ACKNOWLEDGMENTS, string='Evaluator Acknowledgment', copy=False)
    evaluator_date = fields.Date(string='Evaluator Signature Date', copy=False)
    evaluator_signature = fields.Binary(string='Evaluator Signature', attachment=True, copy=False)
    evaluator_comment = fields.Text(string='Evaluator Comment', copy=False)

    employee_acknowledgment = fields.Selection(ACKNOWLEDGMENTS, string='Employee Acknowledgment', copy=False)
    employee_date = fields.Date(string='Employee Signature Date', copy=False)
    employee_signature = fields.Binary(string='Employee Signature', attachment=True, copy=False)
    employee_comment = fields.Text(string='Employee Comment', copy=False)

    attachment_ids = fields.Many2many('ir.attachment', string='Attachments')
    attachment_notes = fields.Text(string='Attachment Notes')

    # Professional interview: career development
    desired_job = fields.Text(string='Desired Job')
    desired_job_notes = fields.Text(string='Desired Job Notes')
    mobility_long = fields.Selection(YES_NO, string='Mobility for a Long Period')
    mobility_short = fields.Selection(YES_NO, string='Mobility for a Short Period')
    mobility_notes = fields.Text(string='Mobility Notes')
    career_preferences = fields.Text(string='Career Preferences')
    career_ambitions = fields.Text(string='Career Ambitions')
    career_notes = fields.Text(string='Career Notes')

    # Professional interview: training
    training_need_ids = fields.One2many('hr.appraisal.training.need', 'appraisal_id', string='Training Needs')
    training_scheme = fields.Text(string='Training Scheme')
    training_scheme_notes = fields.Text(string='Training Scheme Notes')
    training_progress = fields.Text(string='Progress Brought by the Training')
    training_usable = fields.Text(string='Skills Usable Immediately')
    training_relevant = fields.Text(string='Training Suited to the Career Path')
    training_evaluation_notes = fields.Text(string='Training Evaluation Notes')

    # Professional interview: values, ethics and corporate social responsibility
    values_awareness = fields.Selection(YES_NO, string='Aware of the Company Values')
    values_notes = fields.Text(string='Values Notes')
    csr_awareness = fields.Selection(YES_NO, string='Aware of the CSR Policy')
    csr_notes = fields.Text(string='CSR Notes')

    @api.depends('employee_id', 'date_open')
    def _compute_name(self):
        for record in self:
            if record.employee_id and record.date_open:
                record.name = f'{record.employee_id.name} - {record.date_open}'
            elif record.employee_id:
                record.name = record.employee_id.name
            else:
                record.name = _('New Appraisal')

    @api.depends('name')
    def _compute_display_name(self):
        for record in self:
            record.display_name = record.name

    @api.depends('criteria_ids.score', 'criteria_ids.weight')
    def _compute_overall_score(self):
        for record in self:
            total_weight = sum(record.criteria_ids.mapped('weight'))
            if total_weight > 0:
                weighted_scores = sum(c.score * c.weight for c in record.criteria_ids if c.score and c.weight)
                record.overall_score = weighted_scores / total_weight
            else:
                record.overall_score = 0.0

    @api.depends('employee_id', 'appraisal_type', 'interview_date', 'date_open', 'state')
    def _compute_previous_appraisal_id(self):
        for record in self:
            record.previous_appraisal_id = record._get_previous_appraisal()

    def _reference_date(self):
        """The date that orders the interviews of an employee: the day of the interview."""
        self.ensure_one()
        return self.interview_date or self.date_open or fields.Date.to_date(self.create_date) or fields.Date.today()

    def _get_previous_appraisal(self):
        """The last interview of the same type held with the employee before this one. Cancelled
        interviews do not count."""
        self.ensure_one()
        if not self.employee_id:
            return self.browse()
        own_id = self._origin.id
        candidates = self.sudo().search([
            ('employee_id', '=', self.employee_id.id),
            ('appraisal_type', '=', self.appraisal_type),
            ('state', '!=', 'cancel'),
            ('id', '!=', own_id or 0),
        ])
        own_key = (self._reference_date(), own_id or float('inf'))
        earlier = candidates.filtered(lambda candidate: (candidate._reference_date(), candidate.id) < own_key)
        return max(earlier, key=lambda candidate: (candidate._reference_date(), candidate.id), default=self.browse())

    @api.model_create_multi
    def create(self, vals_list):
        appraisals = super().create(vals_list)
        for appraisal in appraisals:
            appraisal._prefill()
        return appraisals

    def action_prefill(self):
        """Button of the form: bring in what the template and the previous interview provide."""
        for appraisal in self:
            appraisal.check_access('write')
            if appraisal.appraisal_type == 'professional':
                if appraisal._carry_over_answers():
                    appraisal.message_post(body=_("Answers carried over from the previous interview."))
            elif appraisal._prefill():
                appraisal.message_post(body=_("Objectives and competencies carried over from the previous appraisal."))
        return True

    def _carry_over_answers(self):
        """Start a professional interview from the answers of the previous one:

        * each answer that is still empty gets the answer given last time;
        * the training needs that are not listed yet are listed again.

        Nothing is replaced, so it can run again.

        An annual appraisal gets its objectives as soon as it is created, read as superuser. These
        answers are different: they are what the employee said to the manager of the time. They
        are only carried over on request (button of the form), and only by a user who can read the
        previous interview.

        :return: whether something was carried over
        """
        self.ensure_one()
        previous = self.previous_appraisal_id
        if self.appraisal_type != 'professional' or not previous:
            return False
        if not previous.has_access('read'):
            raise AccessError(_(
                "The answers of the previous interview can only be carried over by a user who can read it."))

        values = {
            name: previous[name]
            for name in PROFESSIONAL_ANSWERS
            if previous[name] and not self[name]
        }
        listed = set(self.training_need_ids.mapped('name'))
        needs = [
            Command.create(need._carry_over_values())
            for need in previous.training_need_ids
            if need.name not in listed
        ]
        if needs:
            values['training_need_ids'] = needs
        if values:
            self.write(values)
        return bool(values)

    def _prefill(self):
        """Fill an annual appraisal with what does not have to be typed again:

        * the criteria of its template, when it has none;
        * the objectives that the previous appraisal set for the coming year: they become the
          objectives to review;
        * the competencies of the previous appraisal, to be evaluated again, or those of the
          template for a first appraisal.

        Nothing is replaced: only the lines that are missing are added, so it can run again.
        The previous appraisal is read as superuser: its manager may have been somebody else, and
        the new manager needs the objectives that were set, not the appraisal itself.

        :return: whether lines were carried over from the previous appraisal
        """
        self.ensure_one()
        if self.appraisal_type != 'annual':
            return False
        template = self.template_id
        previous = self.previous_appraisal_id.sudo()

        if template and not self.criteria_ids:
            self.criteria_ids = [Command.create({
                'name': criterion.name,
                'category': criterion.category,
                'description': criterion.description,
                'weight': criterion.weight,
                'sequence': criterion.sequence,
            }) for criterion in template.criteria_ids]

        carried = self.objective_past_ids.mapped('origin_objective_id')
        objectives = [
            Command.create(objective._carry_over_values())
            for objective in previous.objective_future_ids
            if objective not in carried
        ]
        self.objective_past_ids = objectives

        listed = {(competency.competency_type, competency.name) for competency in self.competency_ids}
        competencies = [
            Command.create(competency._carry_over_values())
            for competency in (previous.competency_ids or template.competency_ids)
            if (competency.competency_type, competency.name) not in listed
        ]
        self.competency_ids = competencies
        return bool(previous and (objectives or competencies))

    def action_start(self):
        self.write({'state': 'in_progress', 'date_open': fields.Date.today()})

    def action_self_assessment(self):
        self.write({'state': 'self_assessment'})

    def action_manager_assessment(self):
        self.write({'state': 'manager_assessment'})

    def action_pending_signature(self):
        self.write({'state': 'pending_signature'})

    def action_done(self):
        self.write({'state': 'done', 'date_close': fields.Date.today()})

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_reset_to_draft(self):
        self.write({'state': 'draft'})

    def action_reset_draft(self):
        """Alias for action_reset_to_draft for backwards compatibility"""
        return self.action_reset_to_draft()

    def action_load_dowsers_template(self):
        """Load the Dowsers template into this appraisal"""
        self.ensure_one()
        # Find the template - try to find one with "Dowsers" in name, or use the first one
        template = self.env['hr.appraisal.template'].search([
            ('name', 'ilike', 'dowsers')
        ], limit=1)
        if not template:
            # Fall back to any template
            template = self.env['hr.appraisal.template'].search([], limit=1)

        if template:
            self.template_id = template.id
            # Load criteria from template if available
            if template.criteria_ids:
                # Remove existing criteria
                self.criteria_ids.unlink()
                # Create new criteria from template
                for template_criteria in template.criteria_ids:
                    self.env['hr.appraisal.criteria.line'].create({
                        'appraisal_id': self.id,
                        'name': template_criteria.name,
                        'category': template_criteria.category,
                        'description': template_criteria.description,
                        'weight': template_criteria.weight,
                        'sequence': template_criteria.sequence,
                    })
        return True

    def action_schedule_meeting(self):
        """Schedule a calendar meeting for this appraisal"""
        self.ensure_one()
        # Create or update calendar event
        if not self.meeting_id:
            meeting = self.env['calendar.event'].create({
                'name': f'Appraisal Meeting - {self.employee_id.name}',
                'start': self.meeting_date or fields.Datetime.now(),
                'stop': (self.meeting_date or fields.Datetime.now()) + relativedelta(hours=1),
                'partner_ids': [(6, 0, [
                    self.employee_id.user_id.partner_id.id,
                    self.manager_id.user_id.partner_id.id if self.manager_id and self.manager_id.user_id else False,
                ])],
                'description': f'Performance appraisal meeting for {self.employee_id.name}',
            })
            self.meeting_id = meeting.id
        # Return action to open the meeting
        return {
            'type': 'ir.actions.act_window',
            'name': 'Appraisal Meeting',
            'res_model': 'calendar.event',
            'res_id': self.meeting_id.id,
            'view_mode': 'form',
            'target': 'new',
        }
