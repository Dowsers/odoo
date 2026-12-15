# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models
from odoo.exceptions import ValidationError

CLOSED_TASK_STATES = ('1_done', '1_canceled')


class ProjectRequirement(models.Model):
    _name = 'project.requirement'
    _description = 'Project Requirement'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char("Requirement", required=True, tracking=True)
    description = fields.Html("Description")
    project_id = fields.Many2one(
        'project.project', string="Requesting Project", required=True, index=True, ondelete='cascade',
        tracking=True, domain=[('is_template', '=', False)],
        help="The project that needs something.")
    target_project_id = fields.Many2one(
        'project.project', string="Requested Project", required=True, index=True, ondelete='cascade',
        tracking=True, domain=[('is_template', '=', False)],
        help="The project that must provide what is needed.")
    department_id = fields.Many2one(
        'hr.department', string="Requesting Team", related='project_id.department_id', store=True, index='btree_not_null')
    target_department_id = fields.Many2one(
        'hr.department', string="Requested Team", related='target_project_id.department_id', store=True,
        index='btree_not_null')
    state = fields.Selection([
        ('todo', "To Do"),
        ('in_progress', "In Progress"),
        ('done', "Satisfied"),
    ], string="Status", default='todo', required=True, tracking=True, index=True, group_expand=True, copy=False)
    task_ids = fields.Many2many(
        'project.task', 'project_requirement_task_rel', 'requirement_id', 'task_id', string="Tasks", copy=False,
        domain=[('project_id', '!=', False), ('has_template_ancestor', '=', False)],
        help="The tasks that answer the requirement, usually tasks of the requested project.")
    task_count = fields.Integer("Number of Tasks", compute='_compute_task_count')
    closed_task_count = fields.Integer("Number of Closed Tasks", compute='_compute_task_count')
    active = fields.Boolean(default=True)

    @api.depends('task_ids.state')
    def _compute_task_count(self):
        for requirement in self:
            tasks = requirement.task_ids
            requirement.task_count = len(tasks)
            requirement.closed_task_count = len(tasks.filtered(lambda task: task.state in CLOSED_TASK_STATES))

    @api.constrains('project_id', 'target_project_id')
    def _check_projects(self):
        for requirement in self:
            if requirement.project_id == requirement.target_project_id:
                raise ValidationError(self.env._(
                    'The requirement "%(requirement)s" must go from one project to another one: '
                    'choose two different projects.',
                    requirement=requirement.name,
                ))
