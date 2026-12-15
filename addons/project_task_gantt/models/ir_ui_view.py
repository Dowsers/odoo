# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    type = fields.Selection(
        selection_add=[('task_gantt', 'Gantt')],
        ondelete={'task_gantt': 'cascade'},
    )

    def _get_view_info(self):
        return {
            'task_gantt': {'icon': 'fa fa-tasks'},
            **super()._get_view_info(),
        }
