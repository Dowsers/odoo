# -*- coding: utf-8 -*-
from odoo import models, fields

ACHIEVEMENTS = [
    ('exceeded', 'Exceeded'),
    ('met', 'Met'),
    ('partially_met', 'Partially Met'),
    ('not_met', 'Not Met'),
    ('na', 'Not Applicable'),
]


class HrAppraisalObjective(models.Model):
    _name = 'hr.appraisal.objective'
    _description = 'Appraisal Objective'
    _inherit = ['hr.appraisal.line.lock']
    _order = 'sequence, id'

    appraisal_id = fields.Many2one('hr.appraisal.custom', string='Appraisal', required=True, ondelete='cascade')
    sequence = fields.Integer(string='Sequence', default=10)
    name = fields.Char(string='Objective', required=True)
    description = fields.Text(string='Description')
    objective_type = fields.Selection([
        ('past', 'Past'),
        ('future', 'Future'),
    ], string='Type', required=True, default='future')
    achievement = fields.Selection(ACHIEVEMENTS, string='Achievement')
    is_main_objective = fields.Boolean(string='Main Objective', default=False)
    deadline = fields.Date(string='Deadline')
    success_conditions = fields.Text(string='Success Conditions')
    manager_comment = fields.Text(string='Manager Comment')
    notes = fields.Text(string='Notes')
    origin_objective_id = fields.Many2one(
        'hr.appraisal.objective', string='Carried Over From', ondelete='set null', copy=False, index='btree_not_null',
        help="The objective of the previous appraisal that this objective to review comes from.")

    def _carry_over_values(self):
        """Values of the objective to review that the next appraisal gets from this objective."""
        self.ensure_one()
        return {
            'name': self.name,
            'description': self.description,
            'success_conditions': self.success_conditions,
            'deadline': self.deadline,
            'is_main_objective': self.is_main_objective,
            'sequence': self.sequence,
            'objective_type': 'past',
            'origin_objective_id': self.id,
        }
