# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    'name': 'Project - Gantt Chart',
    'version': '19.0.1.0.0',
    'category': 'Services/Project',
    'summary': 'Plan the tasks of the projects on a Gantt chart',
    'description': """
Project - Gantt Chart
=====================
A Gantt chart for the tasks of the Project application, for the Community
edition:

* a new view of the tasks, next to the kanban and the list, and a "Gantt"
  menu showing every project on one chart;
* the list of the tasks on the left, grouped by project (or by any "Group By"
  of the search), with the sub-tasks under their parent;
* one bar per task, from its start date (new field) to its deadline, with the
  progress of the task inside;
* the bars are moved and resized with the mouse; a task without dates is
  planned by drawing its bar on its row;
* the dependencies between tasks are drawn as arrows, created by dragging
  from one bar to another, and the tasks blocked by a task that is pushed
  back can be moved forward automatically;
* the milestones of the projects are shown as diamonds that can be moved;
* four zoom levels (days, weeks, months, year), week-ends and public
  holidays shaded, a marker on today;
* every change of dates made on the chart can be undone.

At installation, the task dependencies and the milestones are enabled on the
existing projects.
    """,
    'author': 'Custom Development',
    'website': '',
    'license': 'LGPL-3',
    'depends': ['project'],
    'data': [
        'views/project_task_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'project_task_gantt/static/src/gantt/**/*',
        ],
        'web.assets_tests': [
            'project_task_gantt/static/tests/tours/**/*',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'uninstall_hook': 'uninstall_hook',
    'installable': True,
    'application': False,
}
