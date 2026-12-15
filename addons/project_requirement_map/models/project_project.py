# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    department_id = fields.Many2one(
        'hr.department', string="Team", tracking=True, index='btree_not_null', ondelete='set null',
        help="The team (department) in charge of the project. The requirement map groups the projects by team.")
    requirement_ids = fields.One2many(
        'project.requirement', 'project_id', string="Requirements", export_string_translation=False)
    target_requirement_ids = fields.One2many(
        'project.requirement', 'target_project_id', string="Requirements to Answer", export_string_translation=False)
    requirement_count = fields.Integer("Open Requirements", compute='_compute_requirement_count')

    @api.depends('requirement_ids.state', 'target_requirement_ids.state')
    @api.depends_context('uid')
    def _compute_requirement_count(self):
        """Requirements not satisfied yet, that the project expresses or must answer."""
        Requirement = self.env['project.requirement']
        counts = dict.fromkeys(self.ids, 0)
        for field_name in ('project_id', 'target_project_id'):
            for project, count in Requirement._read_group(
                [(field_name, 'in', self.ids), ('state', '!=', 'done')], [field_name], ['__count'],
            ):
                counts[project.id] += count
        for project in self:
            project.requirement_count = counts.get(project.id, 0)

    def action_view_requirements(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('project_requirement_map.project_requirement_action')
        action['display_name'] = self.env._("%(name)s's Requirements", name=self.name)
        action['domain'] = ['|', ('project_id', '=', self.id), ('target_project_id', '=', self.id)]
        action['context'] = {'default_project_id': self.id}
        return action

    @api.model
    def requirement_map_get_data(self, project_ids):
        """What the requirement map shows besides the projects: the teams, and
        the requirements that go from one of the given projects to another."""
        Requirement = self.env['project.requirement']
        requirements = []
        if project_ids and Requirement.has_access('read'):
            requirements = [{
                'id': requirement.id,
                'name': requirement.name,
                'state': requirement.state,
                'project_id': requirement.project_id.id,
                'target_project_id': requirement.target_project_id.id,
                'task_count': requirement.task_count,
                'closed_task_count': requirement.closed_task_count,
            } for requirement in Requirement.search([
                ('project_id', 'in', project_ids),
                ('target_project_id', 'in', project_ids),
            ], order='id')]

        Department = self.env['hr.department']
        departments = []
        if Department.has_access('read'):
            departments = [{
                'id': department.id,
                'name': department.name,
                'color': department.color,
            } for department in Department.search([], order='name, id')]

        return {
            'departments': departments,
            'requirements': requirements,
            'can_edit_requirements': Requirement.has_access('create'),
            'can_edit_projects': self.has_access('write'),
        }
