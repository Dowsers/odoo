# -*- coding: utf-8 -*-
from odoo import _, api, models
from odoo.exceptions import AccessError

from .hr_appraisal_signature import SIGNATURE_FIELDS


def is_signature(res_model, res_field):
    return res_model == 'hr.appraisal.custom' and res_field in SIGNATURE_FIELDS


# The signature of an interview is stored as an attachment, which whoever can modify the interview
# could otherwise rewrite directly, around the rules of the interview. The interview writes it as
# the superuser; nobody else does. (A comment, not a docstring: Odoo stores the docstring of the
# last class of a model as the description of the model.)
class IrAttachment(models.Model):
    _inherit = 'ir.attachment'

    def _appraisal_signature_error(self):
        return AccessError(_("The signature of an interview is changed from the interview only."))

    def _check_appraisal_signature(self, vals=None):
        if self.env.su:
            return
        vals = vals or {}
        for attachment in self.sudo():
            if is_signature(attachment.res_model, attachment.res_field) or is_signature(
                vals.get('res_model', attachment.res_model), vals.get('res_field', attachment.res_field)
            ):
                raise self._appraisal_signature_error()

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(is_signature(vals.get('res_model'), vals.get('res_field')) for vals in vals_list):
            raise self._appraisal_signature_error()
        return super().create(vals_list)

    def write(self, vals):
        self._check_appraisal_signature(vals)
        return super().write(vals)

    def unlink(self):
        self._check_appraisal_signature()
        return super().unlink()
