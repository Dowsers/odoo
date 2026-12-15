# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.project_requirement_map import uninstall_hook
from odoo.addons.project_requirement_map.models.project_project import MAP_LAYOUT_PARAMETER


@tagged('post_install', '-at_install')
class TestRequirement(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Project = cls.env['project.project']
        cls.Requirement = cls.env['project.requirement']
        cls.team_1, cls.team_2 = cls.env['hr.department'].create([
            {'name': 'Map Team 1'},
            {'name': 'Map Team 2'},
        ])
        cls.project_a, cls.project_b, cls.project_c = cls.Project.create([
            {'name': 'Map Project A', 'department_id': cls.team_1.id, 'privacy_visibility': 'employees'},
            {'name': 'Map Project B', 'department_id': cls.team_2.id, 'privacy_visibility': 'employees'},
            {'name': 'Map Project C', 'privacy_visibility': 'employees'},
        ])
        cls.internal_user = new_test_user(cls.env, login='map_internal_user', groups='base.group_user')
        cls.project_user = new_test_user(cls.env, login='map_project_user', groups='project.group_project_user')
        cls.project_manager = new_test_user(
            cls.env, login='map_project_manager', groups='project.group_project_manager')

    def _requirement(self, name, source, target, **values):
        return self.Requirement.create({
            'name': name,
            'project_id': source.id,
            'target_project_id': target.id,
            **values,
        })

    # ------------------------------------------------------------------
    # View type
    # ------------------------------------------------------------------

    def test_view_type(self):
        info = self.env['ir.ui.view'].get_view_info()
        self.assertEqual(info['requirement_map']['icon'], 'fa fa-share-alt')
        self.assertTrue(info['requirement_map']['multi_record'])

        views = self.Project.get_views([(False, 'requirement_map'), (False, 'search')])['views']
        self.assertIn('<requirement_map', views['requirement_map']['arch'])

    def test_actions_offer_the_map(self):
        for xmlid in (
            'project.open_view_project_all',
            'project.open_view_project_all_group_stage',
            'project_requirement_map.project_requirement_map_action',
        ):
            action = self.env.ref(xmlid)
            self.assertIn('requirement_map', [view_type for _view_id, view_type in action.views], xmlid)
        # The map is added to the project actions, after the views they open on.
        action = self.env.ref('project.open_view_project_all')
        self.assertEqual(
            [view_type for _view_id, view_type in action.views], ['kanban', 'list', 'requirement_map', 'form'])
        self.assertEqual(action.views[0][0], self.env.ref('project.view_project_kanban').id)
        self.assertFalse(action.views[1][0])
        action = self.env.ref('project.open_view_project_all_group_stage')
        self.assertEqual(
            [view_type for _view_id, view_type in action.views][:3], ['kanban', 'list', 'requirement_map'])
        self.assertEqual(
            self.env.ref('project_requirement_map.project_requirement_map_action').views[0][1], 'requirement_map')

    def test_uninstall_hook_cleans_the_actions(self):
        Action = self.env['ir.actions.act_window']
        mixed = Action.create({'name': 'Mixed', 'res_model': 'project.project', 'view_mode': 'requirement_map,list'})
        alone = Action.create({'name': 'Alone', 'res_model': 'project.project', 'view_mode': 'requirement_map'})
        other = Action.create({'name': 'Other', 'res_model': 'project.project', 'view_mode': 'kanban,form'})

        uninstall_hook(self.env)

        self.assertEqual(mixed.view_mode, 'list')
        self.assertEqual(alone.view_mode, 'kanban,list,form')
        self.assertEqual(other.view_mode, 'kanban,form')
        self.assertEqual(
            self.env.ref('project_requirement_map.project_requirement_map_action').view_mode, 'form')

    # ------------------------------------------------------------------
    # Requirements
    # ------------------------------------------------------------------

    def test_requirement_defaults(self):
        requirement = self._requirement('Needs the library', self.project_a, self.project_b)
        self.assertEqual(requirement.state, 'todo')
        self.assertTrue(requirement.active)
        self.assertEqual(requirement.display_name, 'Needs the library')

    def test_projects_must_differ(self):
        with self.assertRaises(ValidationError):
            self._requirement('To itself', self.project_a, self.project_a)
        requirement = self._requirement('To another', self.project_a, self.project_b)
        with self.assertRaises(ValidationError):
            requirement.target_project_id = self.project_a

    def test_teams_follow_the_projects(self):
        requirement = self._requirement('Needs the library', self.project_a, self.project_c)
        self.assertEqual(requirement.department_id, self.team_1)
        self.assertFalse(requirement.target_department_id)

        self.project_c.department_id = self.team_2
        self.assertEqual(requirement.target_department_id, self.team_2)
        self.project_a.department_id = False
        self.assertFalse(requirement.department_id)
        # The teams can be searched and grouped: they are stored.
        self.assertEqual(self.Requirement.search([('target_department_id', '=', self.team_2.id)]), requirement)

    def test_task_counts(self):
        requirement = self._requirement('Needs the library', self.project_a, self.project_b)
        self.assertEqual((requirement.task_count, requirement.closed_task_count), (0, 0))

        tasks = self.env['project.task'].create([
            {'name': 'Write the library', 'project_id': self.project_b.id},
            {'name': 'Document the library', 'project_id': self.project_b.id},
            {'name': 'Abandoned idea', 'project_id': self.project_b.id},
        ])
        requirement.task_ids = tasks
        self.assertEqual((requirement.task_count, requirement.closed_task_count), (3, 0))
        # The same link, read from the task.
        self.assertEqual(tasks[0].requirement_ids, requirement)

        tasks[0].state = '1_done'
        tasks[2].state = '1_canceled'
        self.assertEqual((requirement.task_count, requirement.closed_task_count), (3, 2))

    def test_project_requirement_count(self):
        self._requirement('A needs B', self.project_a, self.project_b)
        in_progress = self._requirement('A needs C', self.project_a, self.project_c, state='in_progress')
        self._requirement('C needs A', self.project_c, self.project_a, state='done')
        self.assertEqual(self.project_a.requirement_count, 2)
        self.assertEqual(self.project_b.requirement_count, 1)
        self.assertEqual(self.project_c.requirement_count, 1)

        in_progress.state = 'done'
        self.assertEqual(self.project_a.requirement_count, 1)
        self.assertEqual(self.project_c.requirement_count, 0)

    def test_action_view_requirements(self):
        outgoing = self._requirement('A needs B', self.project_a, self.project_b)
        incoming = self._requirement('C needs A', self.project_c, self.project_a)
        other = self._requirement('B needs C', self.project_b, self.project_c)

        action = self.project_a.action_view_requirements()
        self.assertEqual(action['res_model'], 'project.requirement')
        self.assertEqual(action['context'], {'default_project_id': self.project_a.id})
        found = self.Requirement.search(action['domain'])
        self.assertEqual(found, outgoing + incoming)
        self.assertNotIn(other, found)

    def test_requirements_go_with_their_projects(self):
        requirement = self._requirement('A needs B', self.project_a, self.project_b)
        self.project_b.unlink()
        self.assertFalse(requirement.exists())

    # ------------------------------------------------------------------
    # Data of the map
    # ------------------------------------------------------------------

    def test_map_data(self):
        first = self._requirement('A needs B', self.project_a, self.project_b)
        second = self._requirement('B needs A', self.project_b, self.project_a, state='in_progress')
        outside = self._requirement('A needs C', self.project_a, self.project_c)
        first.task_ids = self.env['project.task'].create([
            {'name': 'Done', 'project_id': self.project_b.id, 'state': '1_done'},
            {'name': 'To do', 'project_id': self.project_b.id},
        ])

        data = self.Project.requirement_map_get_data((self.project_a + self.project_b).ids)

        departments = {department['id']: department for department in data['departments']}
        self.assertEqual(departments[self.team_1.id]['name'], 'Map Team 1')
        self.assertIn(self.team_2.id, departments)
        self.assertEqual(set(departments[self.team_1.id]), {'id', 'name', 'color'})
        # Only the requirements between two projects of the map.
        self.assertEqual([requirement['id'] for requirement in data['requirements']], [first.id, second.id])
        self.assertNotIn(outside.id, [requirement['id'] for requirement in data['requirements']])
        self.assertEqual(data['requirements'][0], {
            'id': first.id,
            'name': 'A needs B',
            'state': 'todo',
            'project_id': self.project_a.id,
            'target_project_id': self.project_b.id,
            'task_count': 2,
            'closed_task_count': 1,
        })
        self.assertEqual(data['requirements'][1]['state'], 'in_progress')
        self.assertTrue(data['can_edit_requirements'])
        self.assertTrue(data['can_edit_projects'])
        self.assertEqual(
            set(data),
            {'departments', 'requirements', 'layout', 'can_edit_requirements', 'can_edit_projects', 'can_edit_layout'})

        self.assertEqual(self.Project.requirement_map_get_data([])['requirements'], [])

    def test_map_data_rights(self):
        project_ids = (self.project_a + self.project_b).ids
        self._requirement('A needs B', self.project_a, self.project_b)

        # Standard rights of Project: users read the projects, administrators change them.
        data = self.Project.with_user(self.project_user).requirement_map_get_data(project_ids)
        self.assertTrue(data['can_edit_requirements'])
        self.assertFalse(data['can_edit_projects'])
        self.assertEqual(len(data['requirements']), 1)

        data = self.Project.with_user(self.project_manager).requirement_map_get_data(project_ids)
        self.assertTrue(data['can_edit_requirements'])
        self.assertTrue(data['can_edit_projects'])

        data = self.Project.with_user(self.internal_user).requirement_map_get_data(project_ids)
        self.assertFalse(data['can_edit_requirements'])
        self.assertFalse(data['can_edit_projects'])
        self.assertEqual(len(data['requirements']), 1)

    # ------------------------------------------------------------------
    # Layout of the map: where an administrator has put the teams
    # ------------------------------------------------------------------

    def _layout(self, user=None):
        Project = self.Project.with_user(user) if user else self.Project
        return Project.requirement_map_get_data([])['layout']

    def test_map_layout_is_empty_by_default(self):
        self.env['ir.config_parameter'].set_param(MAP_LAYOUT_PARAMETER, False)
        self.assertEqual(self._layout(), {})
        self.assertEqual(self._layout(self.project_user), {})

        data = self.Project.with_user(self.project_manager).requirement_map_get_data([])
        self.assertTrue(data['can_edit_layout'])
        for user in (self.project_user, self.internal_user):
            self.assertFalse(self.Project.with_user(user).requirement_map_get_data([])['can_edit_layout'])

    def test_map_layout_is_saved_for_every_user(self):
        self.env['ir.config_parameter'].set_param(MAP_LAYOUT_PARAMETER, False)
        key_1, key_2 = 'd%s' % self.team_1.id, 'd%s' % self.team_2.id
        Project = self.Project.with_user(self.project_manager)

        saved = Project.requirement_map_save_layout({key_1: [120.4, -35.6], 'none': [900, 40]})
        self.assertEqual(saved, {key_1: [120, -36], 'none': [900, 40]})
        # Every user gets it, whatever their rights.
        for user in (self.project_manager, self.project_user, self.internal_user):
            self.assertEqual(self._layout(user), saved)

        # The teams that were not on the screen keep their place.
        saved = Project.requirement_map_save_layout({key_2: [400, 300], 'none': [950, 60]})
        self.assertEqual(saved, {key_1: [120, -36], key_2: [400, 300], 'none': [950, 60]})

        # A team that no longer exists is forgotten at the next change.
        self.project_b.department_id = False
        self.team_2.unlink()
        saved = Project.requirement_map_save_layout({key_1: [100, 0]})
        self.assertEqual(saved, {key_1: [100, 0], 'none': [950, 60]})
        self.assertEqual(self._layout(self.project_user), saved)

        # Nothing: the map places the teams by itself again.
        self.assertEqual(Project.requirement_map_save_layout(False), {})
        self.assertEqual(self._layout(self.project_user), {})
        self.assertFalse(self.env['ir.config_parameter'].get_param(MAP_LAYOUT_PARAMETER))

    def test_map_layout_is_for_administrators(self):
        self.env['ir.config_parameter'].set_param(MAP_LAYOUT_PARAMETER, False)
        key = 'd%s' % self.team_1.id
        for user in (self.project_user, self.internal_user):
            with self.assertRaises(AccessError):
                self.Project.with_user(user).requirement_map_save_layout({key: [10, 10]})
            with self.assertRaises(AccessError):
                self.Project.with_user(user).requirement_map_save_layout(False)
        self.assertEqual(self._layout(), {})

    def test_map_layout_must_be_valid(self):
        self.env['ir.config_parameter'].set_param(MAP_LAYOUT_PARAMETER, False)
        key = 'd%s' % self.team_1.id
        Project = self.Project.with_user(self.project_manager)
        Project.requirement_map_save_layout({key: [10, 20]})
        for positions in (
            [[10, 20]],
            {'team': [10, 20]},
            {'d0': [10, 20]},
            {key: [10]},
            {key: [10, 20, 30]},
            {key: ['10', 20]},
            {key: [True, 20]},
            {key: [float('nan'), 20]},
            {key: [10, 1e9]},
            {key: {'x': 10, 'y': 20}},
        ):
            with self.assertRaises(ValidationError, msg=positions):
                Project.requirement_map_save_layout(positions)
        self.assertEqual(self._layout(), {key: [10, 20]})

        # A stored value that is damaged is ignored, not an error for the users.
        self.env['ir.config_parameter'].set_param(MAP_LAYOUT_PARAMETER, 'not json')
        self.assertEqual(self._layout(self.project_user), {})
        self.env['ir.config_parameter'].set_param(MAP_LAYOUT_PARAMETER, '{"%s": [1, 2], "x": [3, 4], "none": "no"}' % key)
        self.assertEqual(self._layout(self.project_user), {key: [1, 2]})

    # ------------------------------------------------------------------
    # Access rights
    # ------------------------------------------------------------------

    def test_internal_user_only_reads(self):
        requirement = self._requirement('A needs B', self.project_a, self.project_b)
        as_user = requirement.with_user(self.internal_user)
        self.assertEqual(as_user.name, 'A needs B')
        with self.assertRaises(AccessError):
            as_user.state = 'done'
        with self.assertRaises(AccessError):
            self.Requirement.with_user(self.internal_user).create({
                'name': 'Not allowed',
                'project_id': self.project_a.id,
                'target_project_id': self.project_b.id,
            })

    def test_project_user_manages_requirements(self):
        Requirement = self.Requirement.with_user(self.project_user)
        requirement = Requirement.create({
            'name': 'A needs B',
            'project_id': self.project_a.id,
            'target_project_id': self.project_b.id,
        })
        requirement.state = 'in_progress'
        self.assertEqual(requirement.state, 'in_progress')
        requirement.unlink()
        self.assertFalse(requirement.exists())
        # The team of a project is a setting of the project: not for a simple user.
        with self.assertRaises(AccessError):
            self.project_a.with_user(self.project_user).department_id = self.team_2
        self.project_a.with_user(self.project_manager).department_id = self.team_2
        self.assertEqual(self.project_a.department_id, self.team_2)

    def test_private_project_hides_its_requirements(self):
        private = self.Project.create({'name': 'Map Private Project', 'privacy_visibility': 'followers'})
        to_private = self._requirement('A needs the private one', self.project_a, private)
        from_private = self._requirement('The private one needs B', private, self.project_b)
        public = self._requirement('A needs B', self.project_a, self.project_b)
        domain = [('id', 'in', (to_private + from_private + public).ids)]

        for user in (self.internal_user, self.project_user):
            self.assertEqual(self.Requirement.with_user(user).search(domain), public, user.login)
            with self.assertRaises(AccessError):
                to_private.with_user(user).name  # noqa: B018
        # The administrators of Project see everything.
        self.assertEqual(
            self.Requirement.with_user(self.project_manager).search(domain), to_private + from_private + public)

        # A follower of the private project sees its requirements.
        private.message_subscribe(partner_ids=self.project_user.partner_id.ids)
        self.assertEqual(
            self.Requirement.with_user(self.project_user).search(domain), to_private + from_private + public)
        self.assertEqual(self.Requirement.with_user(self.internal_user).search(domain), public)

        # The count of the project follows what the user sees.
        private.message_unsubscribe(partner_ids=self.project_user.partner_id.ids)
        self.assertEqual(self.project_a.with_user(self.project_user).requirement_count, 1)
        self.assertEqual(self.project_a.with_user(self.project_manager).requirement_count, 2)
