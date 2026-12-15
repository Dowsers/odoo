# Part of Odoo. See LICENSE file for full copyright and licensing details.

from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.project.models.project_task import CLOSED_STATES

# Local time given to a date set from the Gantt chart when the field is empty.
DEFAULT_START_TIME = time(8, 0)
DEFAULT_END_TIME = time(18, 0)
GANTT_DATE_FIELDS = ('planned_date_begin', 'date_deadline')


class ProjectTask(models.Model):
    _inherit = 'project.task'

    planned_date_begin = fields.Datetime(
        "Start Date", tracking=True, copy=False, index='btree_not_null',
        help="Planned start of the task. With the deadline, it gives the bar of the task in the Gantt chart.")

    @api.constrains('planned_date_begin', 'date_deadline')
    def _check_planned_dates(self):
        for task in self:
            if task.planned_date_begin and task.date_deadline and task.planned_date_begin > task.date_deadline:
                raise ValidationError(self.env._(
                    "The start date of the task \"%(task)s\" must be before its deadline.",
                    task=task.display_name,
                ))

    # ------------------------------------------------------------------
    # Gantt chart: the chart plans by whole days, in the user's time zone
    # ------------------------------------------------------------------

    def _gantt_tz(self):
        return pytz.timezone(self.env.context.get('tz') or self.env.user.tz or 'UTC')

    @staticmethod
    def _gantt_to_local(value, tz):
        """Naive UTC datetime -> naive datetime in ``tz``."""
        return pytz.utc.localize(value).astimezone(tz).replace(tzinfo=None)

    @staticmethod
    def _gantt_to_utc(value, tz):
        """Naive datetime in ``tz`` -> naive UTC datetime."""
        return tz.localize(value).astimezone(pytz.utc).replace(tzinfo=None)

    def _gantt_datetime(self, day, current, default_time, tz):
        """Datetime of the local ``day``, at the local time of ``current`` when
        the field already has a value: moving a bar keeps the hour."""
        local_time = self._gantt_to_local(current, tz).time() if current else default_time
        return self._gantt_to_utc(datetime.combine(day, local_time), tz)

    def _gantt_shift(self, value, days, tz):
        """Shift by whole days in local time (the hour survives a DST change)."""
        return self._gantt_to_utc(self._gantt_to_local(value, tz) + timedelta(days=days), tz)

    def _gantt_non_working_weekdays(self):
        """Week days (0 = Monday) without any working hours in the company calendar."""
        attendances = self.env.company.resource_calendar_id.sudo().attendance_ids
        working = {int(attendance.dayofweek) for attendance in attendances}
        return set(range(7)) - working if working else {5, 6}

    def _gantt_write_dates(self, vals, previous):
        """Write ``vals`` on the task, remembering in ``previous`` the dates it
        had before the first change (what an undo has to restore)."""
        self.ensure_one()
        previous.setdefault(self.id, {
            field: fields.Datetime.to_string(self[field]) or False for field in GANTT_DATE_FIELDS
        })
        self.write(vals)

    def _gantt_push_dependents(self, previous):
        """Finish-to-start: a task blocked by ``self`` that starts before
        ``self`` ends is moved forward to the next working day, with its own
        duration, and so on down the chain. Tasks are never pulled back, and
        closed or unplanned tasks do not move."""
        tz = self._gantt_tz()
        non_working = self._gantt_non_working_weekdays()
        moved = self.browse()
        queue = list(self)
        while queue:
            task = queue.pop(0)
            end = task.date_deadline or task.planned_date_begin
            if not end:
                continue
            end_day = self._gantt_to_local(end, tz).date()
            for successor in task.dependent_ids._filtered_access('write'):
                first = successor.planned_date_begin or successor.date_deadline
                if not first or successor.state in CLOSED_STATES:
                    continue
                first_day = self._gantt_to_local(first, tz).date()
                if first_day > end_day:
                    continue
                new_first_day = end_day + timedelta(days=1)
                while new_first_day.weekday() in non_working:
                    new_first_day += timedelta(days=1)
                days = (new_first_day - first_day).days
                successor._gantt_write_dates({
                    field: self._gantt_shift(successor[field], days, tz)
                    for field in GANTT_DATE_FIELDS if successor[field]
                }, previous)
                moved |= successor
                queue.append(successor)
        return moved

    def gantt_set_dates(self, start_date, end_date, shift_dependents=False):
        """Plan the task from the Gantt chart.

        :param start_date: first day of the bar ('YYYY-MM-DD'), or False to
            leave the start date untouched
        :param end_date: last day of the bar, or False to leave the deadline
            untouched
        :param shift_dependents: also move forward the tasks blocked by this one
        :return: ``previous``, the former dates of every task changed (to pass
            to :meth:`gantt_restore_dates` for an undo) and ``shifted``, the
            ids of the dependent tasks moved
        """
        self.ensure_one()
        tz = self._gantt_tz()
        vals = {}
        if start_date:
            vals['planned_date_begin'] = self._gantt_datetime(
                fields.Date.to_date(start_date), self.planned_date_begin, DEFAULT_START_TIME, tz)
        if end_date:
            vals['date_deadline'] = self._gantt_datetime(
                fields.Date.to_date(end_date), self.date_deadline, DEFAULT_END_TIME, tz)
        start = vals.get('planned_date_begin', self.planned_date_begin)
        end = vals.get('date_deadline', self.date_deadline)
        if start and end and start > end:
            # One-day bar whose kept start hour is later than the deadline hour.
            start_day = self._gantt_to_local(start, tz).date()
            if start_day == self._gantt_to_local(end, tz).date():
                vals['planned_date_begin'] = self._gantt_to_utc(datetime.combine(start_day, time.min), tz)
        previous = {}
        self._gantt_write_dates(vals, previous)
        shifted = self._gantt_push_dependents(previous) if shift_dependents else self.browse()
        return {'previous': previous, 'shifted': shifted.ids}

    def gantt_push_dependents(self):
        """Move forward the tasks blocked by these ones when they start too
        early (called after a dependency is drawn in the Gantt chart)."""
        previous = {}
        shifted = self._gantt_push_dependents(previous)
        return {'previous': previous, 'shifted': shifted.ids}

    @api.model
    def gantt_restore_dates(self, previous):
        """Undo of a Gantt change: put back the dates returned as ``previous``."""
        for task_id, values in previous.items():
            self.browse(int(task_id)).write({
                field: values.get(field) or False for field in GANTT_DATE_FIELDS
            })
        return True

    @api.model
    def gantt_get_extra_data(self, project_ids, date_from, date_to):
        """What the Gantt chart shows besides the tasks: the milestones of the
        projects displayed, the public holidays between the two dates and the
        non-working week days."""
        Milestone = self.env['project.milestone']
        milestones = []
        if project_ids and Milestone.has_access('read'):
            milestones = [{
                'id': milestone.id,
                'name': milestone.name,
                'deadline': fields.Date.to_string(milestone.deadline),
                'is_reached': milestone.is_reached,
                'project_id': milestone.project_id.id,
            } for milestone in Milestone.search([
                ('project_id', 'in', project_ids),
                ('project_id.allow_milestones', '=', True),
                ('deadline', '!=', False),
            ], order='deadline, id')]

        company = self.env.company
        calendar = company.resource_calendar_id
        tz = pytz.timezone(calendar.tz or self.env.user.tz or 'UTC')
        day_from, day_to = fields.Date.to_date(date_from), fields.Date.to_date(date_to)
        holidays = {}
        for leave in self.env['resource.calendar.leaves'].sudo().search([
            ('resource_id', '=', False),
            ('company_id', 'in', [False, company.id]),
            ('calendar_id', 'in', [False, calendar.id]),
            ('date_from', '<=', datetime.combine(day_to, time.max) + timedelta(days=1)),
            ('date_to', '>=', datetime.combine(day_from, time.min) - timedelta(days=1)),
        ], order='date_from'):
            day = self._gantt_to_local(leave.date_from, tz).date()
            last_day = self._gantt_to_local(leave.date_to, tz).date()
            while day <= last_day:
                if day_from <= day <= day_to:
                    holidays.setdefault(fields.Date.to_string(day), leave.name or '')
                day += timedelta(days=1)

        return {
            'milestones': milestones,
            'can_edit_milestones': Milestone.has_access('write'),
            'holidays': [{'date': day, 'name': name} for day, name in sorted(holidays.items())],
            'non_working_weekdays': sorted(self._gantt_non_working_weekdays()),
        }
