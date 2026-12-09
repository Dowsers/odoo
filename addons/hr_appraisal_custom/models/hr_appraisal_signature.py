# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

MODULE = 'hr_appraisal_custom'
PARTIES = ('evaluator', 'employee')
SIGNATURE_FIELDS = tuple(party + '_signature' for party in PARTIES)
# Moved by the buttons of the form: a signature does not cover them, a completed interview does.
WORKFLOW_FIELDS = frozenset({'state', 'date_open', 'date_close', 'meeting_id', 'meeting_date'})
# In the form, the content of a signed or completed interview is read-only. The test bears on the
# dates the server recorded, not on the signatures: a signature being drawn must not turn read-only
# the fields the user has just filled in, since the web client does not save read-only fields.
CONTENT_LOCK = "state == 'done' or employee_signed_on or evaluator_signed_on"
# In the cache of the transaction: the interviews being written, whose own rules have been applied.
WRITTEN_APPRAISALS = 'hr_appraisal_custom.written_appraisals'


def box_fields(party):
    """What a party states in its box, next to its signature."""
    return tuple('%s_%s' % (party, name) for name in ('acknowledgment', 'comment', 'date'))


def trace_fields(party):
    """Who signed the box of a party, and when."""
    return party + '_signed_by', party + '_signed_on'


# Who signs an interview, what a signature covers and what a completed interview still allows.
#
# - Each box is signed by the person it belongs to, from their own account: the employee signs the
#   employee box, the manager or the evaluator the other one. Nobody signs for someone else, and
#   only the author removes a signature. The system records who signed and when.
# - A signature covers the content of the interview: once a box is signed, the content and that box
#   can no longer be changed. To correct something, the people who signed remove their signature.
# - A completed interview is closed: nothing changes any more. Its manager or its evaluator can
#   return it to the signature step (completed too early, for instance); the signatures stay, so
#   the content stays as it was signed until the people who signed remove their signature.
#
# The superuser is not restricted, so that imports and migrations keep working. The rules are
# enforced by create() and write(), whatever the client; the form only mirrors them.
# (A comment, not a docstring: Odoo stores the docstring of the last class of a model as the
# description of the model.)
class HrAppraisalCustom(models.Model):
    _inherit = 'hr.appraisal.custom'

    evaluator_signed_by = fields.Many2one('res.users', string='Evaluator Signature Recorded By', readonly=True,
                                          copy=False)
    evaluator_signed_on = fields.Datetime(string='Evaluator Signature Recorded On', readonly=True, copy=False)
    employee_signed_by = fields.Many2one('res.users', string='Employee Signature Recorded By', readonly=True,
                                         copy=False)
    employee_signed_on = fields.Datetime(string='Employee Signature Recorded On', readonly=True, copy=False)
    can_sign_as_evaluator = fields.Boolean(string='Can Sign as Manager or Evaluator', compute='_compute_can_sign')
    can_sign_as_employee = fields.Boolean(string='Can Sign as Employee', compute='_compute_can_sign')

    @api.depends_context('uid')
    @api.depends('employee_id.user_id', 'evaluator_id.user_id', 'manager_id.user_id')
    def _compute_can_sign(self):
        for appraisal in self:
            appraisal.can_sign_as_evaluator = self.env.user in appraisal._signers('evaluator')
            appraisal.can_sign_as_employee = self.env.user in appraisal._signers('employee')

    def _signers(self, party):
        """The users the box of a party belongs to."""
        self.ensure_one()
        people = self.employee_id if party == 'employee' else self.evaluator_id | self.manager_id
        return people.sudo().user_id

    def _is_signed(self):
        self.ensure_one()
        return any(self[name] for name in SIGNATURE_FIELDS)

    @api.model
    def _appraisal_fields(self):
        """The fields of this module that hold a value of their own: what a completed interview
        closes. The fields other modules add to the interview stay outside."""
        return frozenset(
            name for name, field in self._fields.items()
            if MODULE in field._modules and not field.compute and not field.related
        )

    @api.model
    def _signed_content_fields(self):
        """What a signature covers: the fields of the interview, the workflow and the two boxes
        apart (each box has its own signature)."""
        apart = set(WORKFLOW_FIELDS) | set(SIGNATURE_FIELDS)
        for party in PARTIES:
            apart.update(box_fields(party), trace_fields(party))
        return self._appraisal_fields() - apart

    def _completed_error(self):
        return UserError(_("This interview is completed: it can no longer be modified."))

    def _signed_error(self):
        return UserError(_(
            "This interview is signed: its content can no longer be modified. "
            "To correct it, each person who signed first removes their signature."
        ))

    def _check_signer(self, party):
        """Refuse a signature, or its removal, by anyone but the person the box belongs to."""
        self.ensure_one()
        signers = self._signers(party)
        if self.env.user in signers:
            return
        if not signers:
            raise AccessError(_("This box cannot be signed here: the person it belongs to has no user account."))
        raise AccessError(_(
            "Only %(people)s can sign this box or remove its signature.",
            people=', '.join(signers.mapped('name')),
        ))

    def _check_signature_rules(self, vals):
        """Refuse what a signature or the completion of the interview forbids. Who signs is checked
        once the values are written, on the people the interview then names: see write()."""
        fields_of_the_module = self._appraisal_fields()
        written = {
            name for name, value in vals.items()
            if name in fields_of_the_module
            and not (self._fields[name].type in ('one2many', 'many2many') and not value)
        }
        if not written:
            return
        for party in PARTIES:
            if written.intersection(trace_fields(party)):
                raise UserError(_("Who signed, and when, is recorded by the system."))
        content = written & self._signed_content_fields()
        for appraisal in self:
            if appraisal.state == 'done':
                # The only way out is back to the signature step, for the manager or the evaluator.
                state = vals.get('state', 'done')
                if written - {'state'} or state not in ('done', 'pending_signature'):
                    raise appraisal._completed_error()
                if state != 'done' and self.env.user not in appraisal._signers('evaluator'):
                    raise AccessError(_(
                        "Only the manager or the evaluator of a completed interview can reopen it."
                    ))
                continue
            kept = [
                party for party in PARTIES
                if party + '_signature' not in vals and appraisal[party + '_signature']
            ]
            if kept and content:
                raise appraisal._signed_error()
            for party in kept:
                if written.intersection(box_fields(party)):
                    raise UserError(_(
                        "This acknowledgment is signed: its author removes their signature before it is changed."
                    ))

    def _check_content_open(self):
        """For the lines of an interview: refuse a change once the interview is signed or
        completed. A line written through the interview itself has passed the rules of write()."""
        if self.env.su:
            return
        being_written = set().union(*self.env.cr.cache.get(WRITTEN_APPRAISALS, ()))
        for appraisal in self.sudo():
            if appraisal.id in being_written:
                continue
            if appraisal.state == 'done':
                raise appraisal._completed_error()
            if appraisal._is_signed():
                raise appraisal._signed_error()

    def _log_signature(self, party, added):
        self.ensure_one()
        # Not "user": the translation function reads a local variable of that name as a user.
        author = self.env.user.name
        if party == 'employee':
            if added:
                body = _("%(author)s signed as the employee.", author=author)
            else:
                body = _("%(author)s removed the signature of the employee.", author=author)
        elif added:
            body = _("%(author)s signed as the manager or the evaluator.", author=author)
        else:
            body = _("%(author)s removed the signature of the manager or the evaluator.", author=author)
        self._message_log(body=body)

    @api.model_create_multi
    def create(self, vals_list):
        # A signature given at creation is written afterwards, by write(): it is checked like any
        # other, and the lines the creation brings in (template, previous interview) are there
        # before the signature covers the content.
        apart = SIGNATURE_FIELDS + tuple(name for party in PARTIES for name in trace_fields(party))
        vals_list = [dict(vals) for vals in vals_list]
        later = [{name: vals.pop(name) for name in apart if vals.get(name)} for vals in vals_list]
        if not self.env.su and any(set(values).difference(SIGNATURE_FIELDS) for values in later):
            raise UserError(_("Who signed, and when, is recorded by the system."))
        appraisals = super().create(vals_list)
        for appraisal, values in zip(appraisals, later):
            if values:
                appraisal.write(values)
        return appraisals

    def write(self, vals):
        vals = dict(vals)
        if not self.env.su:
            self._check_signature_rules(vals)
        signed = [party for party in PARTIES if party + '_signature' in vals]
        had_signature, undated = {}, {}
        for party in signed:
            added = bool(vals[party + '_signature'])
            had_signature[party] = self.filtered(party + '_signature')
            if not vals.keys() & set(trace_fields(party)):
                signed_by, signed_on = trace_fields(party)
                vals[signed_by] = self.env.uid if added else False
                vals[signed_on] = fields.Datetime.now() if added else False
            if added and party + '_date' not in vals:
                undated[party] = self.filtered(lambda appraisal, name=party + '_date': not appraisal[name])

        written = self.env.cr.cache.setdefault(WRITTEN_APPRAISALS, [])
        written.append(set(self.ids))
        try:
            result = super().write(vals)
        finally:
            written.pop()

        for party, appraisals in undated.items():
            if appraisals:
                super(HrAppraisalCustom, appraisals).write({party + '_date': fields.Date.context_today(self)})
        for party in signed:
            added = bool(vals[party + '_signature'])
            for appraisal in self:
                if not self.env.su:
                    appraisal._check_signer(party)
                if added or appraisal in had_signature[party]:
                    appraisal._log_signature(party, added)
        return result

    def action_remove_evaluator_signature(self):
        return self.write({'evaluator_signature': False})

    def action_remove_employee_signature(self):
        return self.write({'employee_signature': False})

    def action_reopen(self):
        """Button of the form, for the manager or the evaluator: return a completed interview to
        the signature step. The signatures stay, and with them the content as it was signed."""
        return self.filtered(lambda appraisal: appraisal.state == 'done').write({'state': 'pending_signature'})

    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type == 'form' and all(
            arch.xpath("//field[@name='%s'][not(ancestor::field)]" % name)
            for name in ('state', 'employee_signed_on', 'evaluator_signed_on')
        ):
            content = self._signed_content_fields()
            for node in arch.xpath('//field[not(ancestor::field)]'):
                readonly = node.get('readonly')
                if node.get('name') not in content or readonly in ('1', 'True'):
                    continue
                if readonly and readonly not in ('0', 'False'):
                    node.set('readonly', '(%s) or %s' % (readonly, CONTENT_LOCK))
                else:
                    node.set('readonly', CONTENT_LOCK)
        return arch, view
