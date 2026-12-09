# -*- coding: utf-8 -*-
from odoo import models, fields

from .hr_appraisal_competency import COMPETENCY_TYPES


class HrAppraisalTemplate(models.Model):
    _name = 'hr.appraisal.template'
    _description = 'Appraisal Template'
    _order = 'name'

    name = fields.Char(string='Template Name', required=True)
    description = fields.Text(string='Description')
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    criteria_ids = fields.One2many('hr.appraisal.template.criteria', 'template_id', string='Criteria')
    competency_ids = fields.One2many('hr.appraisal.template.competency', 'template_id', string='Competencies')


class HrAppraisalTemplateCriteria(models.Model):
    _name = 'hr.appraisal.template.criteria'
    _description = 'Appraisal Template Criteria'
    _order = 'sequence, id'

    template_id = fields.Many2one('hr.appraisal.template', string='Template', required=True, ondelete='cascade')
    sequence = fields.Integer(string='Sequence', default=10)
    name = fields.Char(string='Criteria Name', required=True)
    description = fields.Text(string='Description')
    category = fields.Char(string='Category')
    weight = fields.Float(string='Weight', default=1.0)


class HrAppraisalTemplateCompetency(models.Model):
    _name = 'hr.appraisal.template.competency'
    _description = 'Appraisal Template Competency'
    _order = 'sequence, id'

    template_id = fields.Many2one('hr.appraisal.template', string='Template', required=True, ondelete='cascade')
    sequence = fields.Integer(string='Sequence', default=10)
    name = fields.Char(string='Competency', required=True)
    description = fields.Text(string='Description')
    competency_type = fields.Selection(COMPETENCY_TYPES, string='Type', required=True, default='key')

    def _carry_over_values(self):
        """Values of the competency that a first appraisal gets from its template."""
        self.ensure_one()
        return {
            'name': self.name,
            'description': self.description,
            'competency_type': self.competency_type,
            'sequence': self.sequence,
        }
