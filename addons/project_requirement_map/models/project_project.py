# Part of Odoo. See LICENSE file for full copyright and licensing details.

import json
import math
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

# Where a Project administrator has put the teams on the requirement map, for
# every user: {'d<department id>' or 'none' (projects without team): [x, y]}.
MAP_LAYOUT_PARAMETER = 'project_requirement_map.team_layout'
MAP_LAYOUT_KEY = re.compile(r'(none|d[1-9][0-9]{0,8})')
MAP_LAYOUT_MAX_COORDINATE = 100000
MAP_LAYOUT_MAX_TEAMS = 2000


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
            'layout': self._requirement_map_get_layout(),
            'can_edit_requirements': Requirement.has_access('create'),
            'can_edit_projects': self.has_access('write'),
            'can_edit_layout': self._requirement_map_can_edit_layout(),
        }

    @api.model
    def _requirement_map_can_edit_layout(self):
        return self.env.user.has_group('project.group_project_manager')

    @api.model
    def _requirement_map_read_position(self, key, position):
        """The position of a team as it is stored, or None if it is not one."""
        if not isinstance(key, str) or not MAP_LAYOUT_KEY.fullmatch(key):
            return None
        if not isinstance(position, (list, tuple)) or len(position) != 2:
            return None
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
            or abs(value) > MAP_LAYOUT_MAX_COORDINATE
            for value in position
        ):
            return None
        return [round(value) for value in position]

    @api.model
    def _requirement_map_get_layout(self):
        """Where the teams are on the map: empty as long as no administrator
        has arranged them, the map then places them by itself."""
        value = self.env['ir.config_parameter'].sudo().get_param(MAP_LAYOUT_PARAMETER)
        try:
            stored = json.loads(value) if value else {}
        except ValueError:
            stored = {}
        layout = {}
        if isinstance(stored, dict):
            for key, position in stored.items():
                position = self._requirement_map_read_position(key, position)
                if position:
                    layout[key] = position
        return layout

    @api.model
    def requirement_map_save_layout(self, positions):
        """Saves where the teams are on the map, for every user.

        :param positions: ``{'d<department id>' or 'none': [x, y]}`` for the
            teams that are on the screen: the other teams keep the place they
            had. A false value forgets every place: the map places the teams
            by itself again.
        :returns: the layout that is now stored
        """
        if not self._requirement_map_can_edit_layout():
            raise AccessError(self.env._(
                "Only the administrators of the Project application can change the layout of the requirement map."))
        Parameter = self.env['ir.config_parameter'].sudo()
        if not positions:
            Parameter.set_param(MAP_LAYOUT_PARAMETER, False)
            return {}
        if not isinstance(positions, dict) or len(positions) > MAP_LAYOUT_MAX_TEAMS:
            raise ValidationError(self.env._("The layout of the requirement map is not valid."))
        layout = self._requirement_map_get_layout()
        for key, position in positions.items():
            position = self._requirement_map_read_position(key, position)
            if not position:
                raise ValidationError(self.env._("The layout of the requirement map is not valid."))
            layout[key] = position
        # Teams that no longer exist are forgotten.
        department_ids = [int(key[1:]) for key in layout if key != 'none']
        existing_ids = set(
            self.env['hr.department'].sudo().with_context(active_test=False).browse(department_ids).exists().ids)
        layout = {key: position for key, position in layout.items() if key == 'none' or int(key[1:]) in existing_ids}
        Parameter.set_param(MAP_LAYOUT_PARAMETER, json.dumps(layout, sort_keys=True))
        return layout
