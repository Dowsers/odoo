# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import timedelta

from odoo import fields
from odoo.tests import HttpCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestTaskGanttTour(HttpCase):

    def test_gantt_tour(self):
        new_test_user(self.env, login='gantt_tour_user', groups='project.group_project_manager', tz='Europe/Paris', lang='en_US')
        project = self.env['project.project'].create({
            'name': 'Gantt Tour Project',
            'allow_task_dependencies': True,
            'allow_milestones': True,
        })
        today = fields.Datetime.now().replace(hour=10, minute=0, second=0, microsecond=0)
        task_a, task_b, task_c = self.env['project.task'].create([{
            'name': name,
            'project_id': project.id,
            'planned_date_begin': start and today + timedelta(days=start),
            'date_deadline': start and today + timedelta(days=start + 2),
        } for name, start in (('Gantt Tour A', 1), ('Gantt Tour B', 8), ('Gantt Tour C', False))])
        self.env['project.milestone'].create({
            'name': 'Gantt Tour Milestone', 'project_id': project.id, 'deadline': today + timedelta(days=5),
        })
        start_a = task_a.planned_date_begin

        self.start_tour(
            '/odoo/action-project_task_gantt.project_task_gantt_action',
            'project_task_gantt_tour',
            login='gantt_tour_user',
        )

        # The bar of A was dropped 7 days later, where B is ...
        self.assertEqual(task_a.planned_date_begin - start_a, timedelta(days=7))
        self.assertEqual(task_a.date_deadline - task_a.planned_date_begin, timedelta(days=2))
        # ... then B was made dependent on A, and pushed after it.
        self.assertEqual(task_b.depend_on_ids, task_a)
        self.assertGreater(task_b.planned_date_begin, task_a.date_deadline)
        # C had no dates: it was planned by a click on its row.
        self.assertTrue(task_c.planned_date_begin)
        self.assertTrue(task_c.date_deadline)
