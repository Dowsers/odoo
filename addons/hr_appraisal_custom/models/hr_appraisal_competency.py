# -*- coding: utf-8 -*-
from odoo import models, fields

COMPETENCY_TYPES = [
    ('key', 'Key'),
    ('technical', 'Technical'),
    ('soft_skill', 'Soft Skill'),
    ('leadership', 'Leadership'),
    ('other', 'Other'),
]
MASTERY_LEVELS = [
    ('not_applicable', 'Not Applicable'),
    ('in_progress', 'Being Acquired'),
    ('acquired', 'Acquired'),
    ('expert', 'Expert'),
]


class HrAppraisalCompetency(models.Model):
    _name = 'hr.appraisal.competency'
    _description = 'Appraisal Competency'
    _inherit = ['hr.appraisal.line.lock']
    _order = 'sequence, id'

    appraisal_id = fields.Many2one('hr.appraisal.custom', string='Appraisal', required=True, ondelete='cascade')
    sequence = fields.Integer(string='Sequence', default=10)
    name = fields.Char(string='Competency', required=True)
    description = fields.Text(string='Description')
    competency_type = fields.Selection(COMPETENCY_TYPES, string='Type')
    level = fields.Selection([
        ('beginner', 'Beginner'),
        ('intermediate', 'Intermediate'),
        ('advanced', 'Advanced'),
        ('expert', 'Expert'),
    ], string='Level')
    mastery_level = fields.Selection(MASTERY_LEVELS, string='Mastery Level')
    comment = fields.Text(string='Comment')
    notes = fields.Text(string='Notes')
    origin_competency_id = fields.Many2one(
        'hr.appraisal.competency', string='Carried Over From', ondelete='set null', copy=False,
        index='btree_not_null',
        help="The competency of the previous appraisal that this competency comes from.")
    previous_mastery_level = fields.Selection(related='origin_competency_id.mastery_level', string='Previous Level')

    def _carry_over_values(self):
        """Values of the competency that the next appraisal gets from this one: the competency is
        listed again, its evaluation is not copied."""
        self.ensure_one()
        return {
            'name': self.name,
            'description': self.description,
            'competency_type': self.competency_type,
            'sequence': self.sequence,
            'origin_competency_id': self.id,
        }
