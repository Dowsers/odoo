# -*- coding: utf-8 -*-
from odoo import api, models


# Line of an interview (objective, competency, criterion, goal, training need). It is part of what
# the signatures cover, so it follows the interview: no line is added, changed or removed once the
# interview is signed or completed, by the form or otherwise. (A comment, not a docstring: the
# models that inherit this one would take the docstring as their description.)
class HrAppraisalLineLock(models.AbstractModel):
    _name = 'hr.appraisal.line.lock'
    _description = 'Appraisal Line Covered by the Signatures'

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        # Checked on the lines as created: their interview may come from the context.
        lines.appraisal_id._check_content_open()
        return lines

    def write(self, vals):
        self.appraisal_id._check_content_open()
        result = super().write(vals)
        if 'appraisal_id' in vals:
            self.appraisal_id._check_content_open()
        return result

    def unlink(self):
        self.appraisal_id._check_content_open()
        return super().unlink()
