# Part of Odoo. See LICENSE file for full copyright and licensing details.

from . import models

MAP_VIEW_TYPE = 'requirement_map'


def uninstall_hook(env):
    """Remove the map from the window actions: an action listing a view type
    that no longer exists cannot be opened."""
    actions = env['ir.actions.act_window'].with_context(active_test=False).search([
        ('view_mode', 'like', MAP_VIEW_TYPE),
    ])
    for action in actions:
        modes = [mode for mode in action.view_mode.split(',') if mode != MAP_VIEW_TYPE]
        action.view_mode = ','.join(modes) or 'kanban,list,form'
