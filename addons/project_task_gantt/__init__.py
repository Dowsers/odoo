# Part of Odoo. See LICENSE file for full copyright and licensing details.

from . import models

GANTT_VIEW_TYPE = 'task_gantt'


def post_init_hook(env):
    """A Gantt chart needs the task dependencies and the milestones: enable
    both features on the existing projects (same effect as ticking the two
    boxes in the settings of each project)."""
    projects = env['project.project'].with_context(active_test=False).search([
        ('is_template', '=', False),
        '|', ('allow_task_dependencies', '=', False), ('allow_milestones', '=', False),
    ])
    projects.write({'allow_task_dependencies': True, 'allow_milestones': True})


def uninstall_hook(env):
    """Remove the Gantt view from the window actions: an action listing a
    view type that no longer exists cannot be opened."""
    actions = env['ir.actions.act_window'].with_context(active_test=False).search([
        ('view_mode', 'like', GANTT_VIEW_TYPE),
    ])
    for action in actions:
        modes = [mode for mode in action.view_mode.split(',') if mode != GANTT_VIEW_TYPE]
        action.view_mode = ','.join(modes) or 'list,form'
