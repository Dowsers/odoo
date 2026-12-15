# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class ProjectTask(models.Model):
    _inherit = 'project.task'

    requirement_ids = fields.Many2many(
        'project.requirement', 'project_requirement_task_rel', 'task_id', 'requirement_id', string="Requirements",
        copy=False, help="The requirements between projects that this task answers.")
