# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import datetime

from odoo.exceptions import ValidationError
from odoo.fields import Datetime
from odoo.tests import TransactionCase, tagged

from odoo.addons.project_task_gantt import post_init_hook, uninstall_hook


@tagged('post_install', '-at_install')
class TestTaskGantt(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Paris: UTC+1 in winter, UTC+2 from 2027-03-28.
        cls.env = cls.env(context=dict(cls.env.context, tz='Europe/Paris'))
        cls.env.company.resource_calendar_id = cls.env['resource.calendar'].create({
            'name': 'Gantt test, Monday to Friday',
            'tz': 'Europe/Paris',
        })
        cls.project = cls.env['project.project'].create({
            'name': 'Gantt Project',
            'allow_task_dependencies': True,
            'allow_milestones': True,
        })
        cls.Task = cls.env['project.task']

    def _task(self, name, start=False, end=False, **values):
        return self.Task.create({
            'name': name,
            'project_id': self.project.id,
            'planned_date_begin': start,
            'date_deadline': end,
            **values,
        })

    def _days(self, task):
        """First and last local day of the bar of the task."""
        return tuple(
            value and str(Datetime.context_timestamp(task, value).date())
            for value in (task.planned_date_begin, task.date_deadline)
        )

    # ------------------------------------------------------------------
    # View type
    # ------------------------------------------------------------------

    def test_view_type(self):
        info = self.env['ir.ui.view'].get_view_info()
        self.assertEqual(info['task_gantt']['icon'], 'fa fa-tasks')
        self.assertTrue(info['task_gantt']['multi_record'])

        views = self.Task.get_views([(False, 'task_gantt'), (False, 'search')])['views']
        self.assertIn('<task_gantt', views['task_gantt']['arch'])
        self.assertIn('date_start="planned_date_begin"', views['task_gantt']['arch'])

    def test_actions_offer_the_gantt_view(self):
        for xmlid in (
            'project.act_project_project_2_project_task_all',
            'project.action_view_task',
            'project.action_view_my_task',
            'project.action_view_all_task',
            'project_task_gantt.project_task_gantt_action',
        ):
            action = self.env.ref(xmlid)
            self.assertIn('task_gantt', [view_type for _view_id, view_type in action.views], xmlid)
        # The chart is added to the task actions, it does not become their first view.
        self.assertEqual(self.env.ref('project.action_view_task').views[0][1], 'kanban')
        self.assertEqual(self.env.ref('project.action_view_all_task').views[0][1], 'list')
        self.assertEqual(self.env.ref('project_task_gantt.project_task_gantt_action').views[0][1], 'task_gantt')

    def test_uninstall_hook_cleans_the_actions(self):
        gantt_action = self.env.ref('project_task_gantt.project_task_gantt_action')
        other_action = self.env['ir.actions.act_window'].create({
            'name': 'Tasks', 'res_model': 'project.task', 'view_mode': 'task_gantt',
        })
        uninstall_hook(self.env)
        self.assertEqual(gantt_action.view_mode, 'list,kanban,form')
        self.assertEqual(other_action.view_mode, 'list,form')

    def test_post_init_hook_enables_dependencies_and_milestones(self):
        project = self.env['project.project'].create({
            'name': 'Plain project', 'allow_task_dependencies': False, 'allow_milestones': False,
        })
        post_init_hook(self.env)
        self.assertTrue(project.allow_task_dependencies)
        self.assertTrue(project.allow_milestones)

    # ------------------------------------------------------------------
    # Dates
    # ------------------------------------------------------------------

    def test_start_after_deadline_is_refused(self):
        with self.assertRaises(ValidationError):
            self._task('Wrong', start='2027-03-05 08:00:00', end='2027-03-04 08:00:00')
        task = self._task('Right', start='2027-03-01 08:00:00', end='2027-03-04 08:00:00')
        with self.assertRaises(ValidationError):
            task.date_deadline = '2027-02-26 08:00:00'

    def test_set_dates_on_a_task_without_dates(self):
        task = self._task('New')
        result = task.gantt_set_dates('2027-03-01', '2027-03-05')
        # 08:00 and 18:00 in Paris
        self.assertEqual(task.planned_date_begin, datetime(2027, 3, 1, 7, 0))
        self.assertEqual(task.date_deadline, datetime(2027, 3, 5, 17, 0))
        self.assertEqual(result['previous'], {task.id: {'planned_date_begin': False, 'date_deadline': False}})
        self.assertEqual(result['shifted'], [])

    def test_set_dates_keeps_the_local_hour(self):
        # 06:00 in Paris, before and after the change to summer time
        task = self._task('Deadline only', end='2027-03-10 05:00:00')
        task.gantt_set_dates(False, '2027-04-10')
        self.assertFalse(task.planned_date_begin, "the start date was not asked for")
        self.assertEqual(task.date_deadline, datetime(2027, 4, 10, 4, 0))

    def test_set_dates_leaves_the_other_date(self):
        task = self._task('Both', start='2027-03-01 07:00:00', end='2027-03-05 17:00:00')
        task.gantt_set_dates('2027-02-24', False)
        self.assertEqual(self._days(task), ('2027-02-24', '2027-03-05'))
        task.gantt_set_dates(False, '2027-03-12')
        self.assertEqual(self._days(task), ('2027-02-24', '2027-03-12'))

    def test_one_day_bar_with_an_early_deadline(self):
        # Deadline at 06:00: a start on the same day cannot be at 08:00.
        task = self._task('Early', end='2027-03-10 05:00:00')
        task.gantt_set_dates('2027-03-10', '2027-03-10')
        self.assertEqual(task.planned_date_begin, datetime(2027, 3, 9, 23, 0), "midnight in Paris")
        self.assertEqual(self._days(task), ('2027-03-10', '2027-03-10'))

    def test_restore_dates(self):
        task = self._task('Undo', start='2027-03-01 07:00:00', end='2027-03-05 17:00:00', priority='1')
        result = task.gantt_set_dates('2027-03-08', '2027-03-12')
        self.assertEqual(self._days(task), ('2027-03-08', '2027-03-12'))
        previous = {str(task_id): dict(values, priority='0') for task_id, values in result['previous'].items()}
        self.Task.gantt_restore_dates(previous)
        self.assertEqual(task.planned_date_begin, datetime(2027, 3, 1, 7, 0))
        self.assertEqual(task.date_deadline, datetime(2027, 3, 5, 17, 0))
        self.assertEqual(task.priority, '1', "only the two dates are restored")

    # ------------------------------------------------------------------
    # Dependencies
    # ------------------------------------------------------------------

    def _chain(self):
        """A (Mon 1 - Wed 3 March 2027) <- B (Thu 4 - Fri 5) <- C (Mon 8 - Tue 9)."""
        task_a = self._task('A', start='2027-03-01 07:00:00', end='2027-03-03 17:00:00')
        task_b = self._task('B', start='2027-03-04 07:00:00', end='2027-03-05 17:00:00',
                            depend_on_ids=[(4, task_a.id)])
        task_c = self._task('C', start='2027-03-08 07:00:00', end='2027-03-09 17:00:00',
                            depend_on_ids=[(4, task_b.id)])
        return task_a, task_b, task_c

    def test_dependents_are_pushed_forward(self):
        task_a, task_b, task_c = self._chain()
        result = task_a.gantt_set_dates(False, '2027-03-05', shift_dependents=True)
        self.assertEqual(self._days(task_a), ('2027-03-01', '2027-03-05'))
        # B starts on the next working day (Monday), C after B; durations are kept.
        self.assertEqual(self._days(task_b), ('2027-03-08', '2027-03-09'))
        self.assertEqual(self._days(task_c), ('2027-03-10', '2027-03-11'))
        self.assertEqual(task_b.planned_date_begin, datetime(2027, 3, 8, 7, 0), "the hour is kept")
        self.assertEqual(result['shifted'], [task_b.id, task_c.id])
        self.assertEqual(set(result['previous']), {task_a.id, task_b.id, task_c.id})

        self.Task.gantt_restore_dates({str(task_id): values for task_id, values in result['previous'].items()})
        self.assertEqual(self._days(task_a), ('2027-03-01', '2027-03-03'))
        self.assertEqual(self._days(task_b), ('2027-03-04', '2027-03-05'))
        self.assertEqual(self._days(task_c), ('2027-03-08', '2027-03-09'))

    def test_dependents_stay_without_the_option(self):
        task_a, task_b, _task_c = self._chain()
        result = task_a.gantt_set_dates(False, '2027-03-05')
        self.assertEqual(self._days(task_b), ('2027-03-04', '2027-03-05'))
        self.assertEqual(result['shifted'], [])

    def test_dependents_are_not_pulled_back(self):
        task_a, task_b, task_c = self._chain()
        result = task_a.gantt_set_dates('2027-02-22', '2027-02-24', shift_dependents=True)
        self.assertEqual(result['shifted'], [])
        self.assertEqual(self._days(task_b), ('2027-03-04', '2027-03-05'))
        self.assertEqual(self._days(task_c), ('2027-03-08', '2027-03-09'))

    def test_closed_and_unplanned_dependents_do_not_move(self):
        task_a = self._task('A', start='2027-03-01 07:00:00', end='2027-03-03 17:00:00')
        done = self._task('Done', start='2027-03-02 07:00:00', end='2027-03-03 17:00:00',
                          depend_on_ids=[(4, task_a.id)])
        done.state = '1_done'
        unplanned = self._task('Unplanned', depend_on_ids=[(4, task_a.id)])
        deadline_only = self._task('Deadline only', end='2027-03-03 17:00:00',
                                   depend_on_ids=[(4, task_a.id)])
        result = task_a.gantt_set_dates(False, '2027-03-10', shift_dependents=True)
        self.assertEqual(result['shifted'], [deadline_only.id])
        self.assertEqual(self._days(done), ('2027-03-02', '2027-03-03'))
        self.assertEqual(self._days(unplanned), (False, False))
        self.assertEqual(self._days(deadline_only), (False, '2027-03-11'))

    def test_push_after_a_new_dependency(self):
        task_a = self._task('A', start='2027-03-01 07:00:00', end='2027-03-03 17:00:00')
        task_b = self._task('B', start='2027-03-02 07:00:00', end='2027-03-04 17:00:00')
        task_b.depend_on_ids = [(4, task_a.id)]
        result = task_a.gantt_push_dependents()
        self.assertEqual(result['shifted'], [task_b.id])
        self.assertEqual(self._days(task_b), ('2027-03-04', '2027-03-06'))

    # ------------------------------------------------------------------
    # Milestones and non-working days
    # ------------------------------------------------------------------

    def test_extra_data(self):
        other_project = self.env['project.project'].create({'name': 'Other', 'allow_milestones': True})
        Milestone = self.env['project.milestone']
        milestone = Milestone.create({'name': 'V1', 'project_id': self.project.id, 'deadline': '2027-03-19'})
        Milestone.create({'name': 'No date', 'project_id': self.project.id})
        Milestone.create({'name': 'Elsewhere', 'project_id': other_project.id, 'deadline': '2027-03-19'})
        # Not a French public holiday: the database may already hold those.
        self.env['resource.calendar.leaves'].create({
            'name': 'Company day',
            'date_from': '2027-07-19 22:00:00',
            'date_to': '2027-07-20 21:59:59',
        })

        data = self.Task.gantt_get_extra_data(self.project.ids, '2027-01-01', '2027-12-31')
        self.assertEqual(data['milestones'], [{
            'id': milestone.id, 'name': 'V1', 'deadline': '2027-03-19', 'is_reached': False,
            'project_id': self.project.id,
        }])
        self.assertTrue(data['can_edit_milestones'])
        self.assertIn({'date': '2027-07-20', 'name': 'Company day'}, data['holidays'])
        self.assertNotIn('2027-07-19', [holiday['date'] for holiday in data['holidays']])
        self.assertNotIn('2027-07-21', [holiday['date'] for holiday in data['holidays']])
        self.assertEqual(data['non_working_weekdays'], [5, 6])

        data = self.Task.gantt_get_extra_data([], '2027-09-06', '2027-09-10')
        self.assertEqual(data['milestones'], [])
        self.assertEqual(data['holidays'], [])
