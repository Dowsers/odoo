# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.tests import HttpCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestRequirementMapTour(HttpCase):

    def test_requirement_map_tour(self):
        new_test_user(
            self.env, login='map_tour_user', groups='project.group_project_manager', tz='Europe/Paris', lang='en_US')
        team_1, team_2 = self.env['hr.department'].create([
            {'name': 'Map Tour Team 1'},
            {'name': 'Map Tour Team 2'},
        ])
        project_a, project_b, project_c = self.env['project.project'].create([
            {'name': 'Map Tour A', 'department_id': team_1.id, 'privacy_visibility': 'employees'},
            {'name': 'Map Tour B', 'department_id': team_2.id, 'privacy_visibility': 'employees'},
            {'name': 'Map Tour C', 'privacy_visibility': 'employees'},
        ])
        self.env['project.task'].create([
            {'name': 'Map Tour Task %s' % index, 'project_id': project.id}
            for project, count in ((project_a, 6), (project_b, 3), (project_c, 1))
            for index in range(count)
        ])
        existing = self.env['project.requirement'].create({
            'name': 'Map Tour Review',
            'project_id': project_b.id,
            'target_project_id': project_a.id,
        })

        self.env['ir.config_parameter'].set_param('project_requirement_map.team_layout', False)

        self.start_tour(
            '/odoo/action-project_requirement_map.project_requirement_map_action',
            'project_requirement_map_tour',
            login='map_tour_user',
        )

        # The project C was dropped in the team 2 ...
        self.assertEqual(project_c.department_id, team_2)
        # ... then an arrow was drawn from A to C ...
        created = self.env['project.requirement'].search([('name', '=', 'Map Tour Library')])
        self.assertEqual(len(created), 1)
        self.assertEqual(created.project_id, project_a)
        self.assertEqual(created.target_project_id, project_c)
        self.assertEqual(created.state, 'todo')
        self.assertEqual((created.department_id, created.target_department_id), (team_1, team_2))
        # ... and the requirement that was there was opened from its arrow and satisfied.
        self.assertEqual(existing.state, 'done')
        # Last, the team 1 was dragged to the top left corner of the map, and
        # the place of the two teams of the map was saved for every user.
        layout = self.env['project.project']._requirement_map_get_layout()
        key_1, key_2 = 'd%s' % team_1.id, 'd%s' % team_2.id
        self.assertEqual(set(layout), {key_1, key_2})
        self.assertLess(layout[key_1][0], layout[key_2][0])
        self.assertLess(layout[key_1][1], layout[key_2][1])
