# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import fields, models


class IrUiView(models.Model):
    _inherit = 'ir.ui.view'

    type = fields.Selection(
        selection_add=[('requirement_map', 'Requirement Map')],
        ondelete={'requirement_map': 'cascade'},
    )

    def _get_view_info(self):
        return {
            'requirement_map': {'icon': 'fa fa-share-alt'},
            **super()._get_view_info(),
        }
