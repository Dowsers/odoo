# -*- coding: utf-8 -*-
from odoo import models, fields


class HrAppraisalTrainingNeed(models.Model):
    _name = 'hr.appraisal.training.need'
    _description = 'Appraisal Training Need'
    _inherit = ['hr.appraisal.line.lock']
    _order = 'sequence, id'

    appraisal_id = fields.Many2one('hr.appraisal.custom', string='Appraisal', required=True, ondelete='cascade')
    sequence = fields.Integer(string='Sequence', default=10)
    name = fields.Char(string='Training', required=True)
    details = fields.Text(string='Additional Information')
    category = fields.Char(string='Categories')
    priority = fields.Selection([
        ('1', 'Priority 1'),
        ('2', 'Priority 2'),
        ('3', 'Priority 3'),
    ], string='Priority')
    notes = fields.Text(string='Notes')

    def _carry_over_values(self):
        """Values of the training need that the next professional interview lists again."""
        self.ensure_one()
        return {
            'name': self.name,
            'details': self.details,
            'category': self.category,
            'priority': self.priority,
            'notes': self.notes,
            'sequence': self.sequence,
        }
