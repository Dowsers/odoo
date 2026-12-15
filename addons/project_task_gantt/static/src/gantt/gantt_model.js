import { _t } from "@web/core/l10n/translation";
import { deserializeDate, deserializeDateTime } from "@web/core/l10n/dates";
import { KeepLast } from "@web/core/utils/concurrency";
import { Model } from "@web/model/model";
import { dayNumber, dayToString, stringToDay, today } from "./gantt_dates";

const { DateTime } = luxon;

const CLOSED_STATES = ["1_done", "1_canceled"];
const RELATIONAL_TYPES = ["many2one", "many2many", "one2many"];
const MAX_GROUP_LEVELS = 3;
// Dates further than this from today do not widen the chart (5 and 10 years).
const MAX_DAYS_BEFORE = 1830;
const MAX_DAYS_AFTER = 3660;

function byDate(a, b) {
    return (
        (a.barStart ?? Infinity) - (b.barStart ?? Infinity) ||
        (a.barEnd ?? Infinity) - (b.barEnd ?? Infinity) ||
        a.sequence - b.sequence ||
        a.id - b.id
    );
}

export class TaskGanttModel extends Model {
    setup(params) {
        this.meta = params;
        this.keepLast = new KeepLast();
        // Rank of each task among the rows. Tasks are sorted by date when a
        // search is run, then keep their row while they are planned: a bar
        // that is moved must not jump to another row.
        this.order = new Map();
        this.searchParams = null;
        this.data = null;
    }

    async load(searchParams) {
        this.searchParams = searchParams;
        this.order = new Map();
        await this.fetch();
    }

    async reload() {
        await this.fetch();
        this.notify();
    }

    hasData() {
        return Boolean(this.data && this.data.tasks.length);
    }

    /**
     * The fields the rows are grouped by: the "Group By" of the search, or
     * the default one of the view. Date groupings make no sense on a time
     * axis and are ignored.
     */
    get groupByFields() {
        const { fields, defaultGroupBy } = this.meta;
        const names = (this.searchParams.groupBy || [])
            .map((groupBy) => groupBy.split(":")[0])
            .filter((name) => fields[name] && !["date", "datetime"].includes(fields[name].type));
        const groupBy = names.length ? [...new Set(names)] : defaultGroupBy;
        return groupBy.filter((name) => fields[name]).slice(0, MAX_GROUP_LEVELS);
    }

    getSpecification(groupByFields) {
        const { fields, dateStart, dateStop } = this.meta;
        const relational = { fields: { display_name: {} } };
        const specification = {
            name: {},
            [dateStart]: {},
            [dateStop]: {},
            project_id: relational,
            parent_id: relational,
            stage_id: relational,
            milestone_id: relational,
            user_ids: relational,
            depend_on_ids: {},
            state: {},
            color: {},
            sequence: {},
            allocated_hours: {},
            progress: {},
            subtask_count: {},
            closed_subtask_count: {},
            allow_task_dependencies: {},
            allow_milestones: {},
        };
        for (const name of groupByFields) {
            if (!(name in specification)) {
                specification[name] = RELATIONAL_TYPES.includes(fields[name].type) ? relational : {};
            }
        }
        for (const name of Object.keys(specification)) {
            if (!fields[name]) {
                delete specification[name];
            }
        }
        return specification;
    }

    async fetch() {
        const { resModel, limit } = this.meta;
        const { domain, context } = this.searchParams;
        const groupByFields = this.groupByFields;
        const result = await this.keepLast.add(
            this.orm.webSearchRead(resModel, domain, {
                specification: this.getSpecification(groupByFields),
                limit,
                context,
            })
        );
        const tasks = result.records.map((record) => this.makeTask(record));
        const projectIds = [...new Set(tasks.map((task) => task.projectId).filter(Boolean))];
        const taskExtent = this.getExtent(tasks, []);
        const extra = await this.keepLast.add(
            this.orm.call(resModel, "gantt_get_extra_data", [
                projectIds,
                dayToString(taskExtent.min - 400),
                dayToString(taskExtent.max + 800),
            ])
        );

        const now = today();
        const milestones = new Map();
        const allMilestones = [];
        for (const values of extra.milestones) {
            const day = stringToDay(values.deadline);
            const milestone = {
                id: values.id,
                name: values.name,
                day,
                isReached: values.is_reached,
                isLate: !values.is_reached && day < now,
                projectId: values.project_id,
            };
            if (!milestones.has(milestone.projectId)) {
                milestones.set(milestone.projectId, []);
            }
            milestones.get(milestone.projectId).push(milestone);
            allMilestones.push(milestone);
        }

        let rank = this.order.size;
        for (const task of tasks.filter((task) => !this.order.has(task.id)).sort(byDate)) {
            this.order.set(task.id, rank++);
        }

        this.data = {
            tasks,
            taskById: new Map(tasks.map((task) => [task.id, task])),
            tree: this.groupTasks(tasks, groupByFields, ""),
            groupByFields,
            milestones,
            holidays: new Map(extra.holidays.map(({ date, name }) => [stringToDay(date), name])),
            nonWorkingWeekdays: new Set(extra.non_working_weekdays),
            canEditMilestones: extra.can_edit_milestones,
            extent: this.getExtent(tasks, allMilestones),
            count: result.length,
            truncated: result.length > tasks.length,
        };
    }

    parseDate(fieldName, value) {
        if (!value) {
            return null;
        }
        return this.meta.fields[fieldName].type === "date"
            ? deserializeDate(value)
            : deserializeDateTime(value);
    }

    makeTask(record) {
        const { dateStart, dateStop } = this.meta;
        const startDt = this.parseDate(dateStart, record[dateStart]);
        const endDt = this.parseDate(dateStop, record[dateStop]);
        const start = startDt ? dayNumber(startDt) : null;
        let end = endDt ? dayNumber(endDt) : null;
        if (start !== null && end !== null && end < start) {
            end = start;
        }
        const isClosed = CLOSED_STATES.includes(record.state);
        let progress = 0;
        if (record.state === "1_done") {
            progress = 1;
        } else if (record.allocated_hours > 0 && record.progress) {
            // hr_timesheet: hours spent / allocated hours
            progress = record.progress;
        } else if (record.subtask_count > 0) {
            progress = record.closed_subtask_count / record.subtask_count;
        }
        return {
            id: record.id,
            name: record.name,
            record,
            projectId: record.project_id ? record.project_id.id : false,
            parentId: record.parent_id ? record.parent_id.id : false,
            stage: record.stage_id ? record.stage_id.display_name : "",
            milestone: record.milestone_id || null,
            users: record.user_ids || [],
            dependOn: record.depend_on_ids || [],
            state: record.state,
            isClosed,
            start,
            end,
            startDt,
            endDt,
            // The bar: a task with a single date is drawn on one day.
            barStart: start ?? end,
            barEnd: end ?? start,
            color: record.color || 0,
            sequence: record.sequence || 0,
            progress: Math.min(1, Math.max(0, progress)),
            isOverdue: !isClosed && endDt !== null && endDt < DateTime.local(),
            allowDependencies: Boolean(record.allow_task_dependencies),
            allowMilestones: Boolean(record.allow_milestones),
        };
    }

    getExtent(tasks, milestones) {
        const now = today();
        let min = now;
        let max = now;
        for (const task of tasks) {
            if (task.barStart !== null) {
                min = Math.min(min, task.barStart);
                max = Math.max(max, task.barEnd);
            }
        }
        for (const milestone of milestones) {
            min = Math.min(min, milestone.day);
            max = Math.max(max, milestone.day);
        }
        return {
            min: Math.max(min, now - MAX_DAYS_BEFORE),
            max: Math.min(max, now + MAX_DAYS_AFTER),
        };
    }

    // ------------------------------------------------------------------
    // Rows: groups, tasks and their sub-tasks
    // ------------------------------------------------------------------

    /**
     * @returns {Object[]} the values of `fieldName` a task is grouped under
     *  (several for a many2many: the task then has one row per value)
     */
    getGroupValues(task, fieldName) {
        const field = this.meta.fields[fieldName];
        const value = task.record[fieldName];
        const none = { key: "false", label: _t("None"), value: false, isNone: true };
        if (field.type === "many2one") {
            return value ? [{ key: value.id, label: value.display_name, value: value.id }] : [none];
        }
        if (field.type === "many2many" || field.type === "one2many") {
            return value.length
                ? value.map((v) => ({ key: v.id, label: v.display_name, value: v.id }))
                : [none];
        }
        if (field.type === "selection") {
            const option = (field.selection || []).find(([key]) => key === value);
            return option ? [{ key: value, label: option[1], value }] : [none];
        }
        if (field.type === "boolean") {
            return [{ key: String(value), label: value ? _t("Yes") : _t("No"), value }];
        }
        return value || value === 0 ? [{ key: String(value), label: String(value), value }] : [none];
    }

    groupTasks(tasks, groupByFields, path) {
        if (!groupByFields.length) {
            return this.makeTaskRows(tasks, path);
        }
        const [fieldName, ...otherFields] = groupByFields;
        const groups = new Map();
        for (const task of tasks) {
            for (const groupValue of this.getGroupValues(task, fieldName)) {
                if (!groups.has(groupValue.key)) {
                    groups.set(groupValue.key, { ...groupValue, tasks: [] });
                }
                groups.get(groupValue.key).tasks.push(task);
            }
        }
        return [...groups.values()]
            .sort((a, b) => Boolean(a.isNone) - Boolean(b.isNone) || a.label.localeCompare(b.label))
            .map((group) => {
                const key = `${path}/${fieldName}:${group.key}`;
                return {
                    type: "group",
                    key,
                    label: group.label,
                    fieldName,
                    value: group.value,
                    projectId: fieldName === "project_id" ? group.value : false,
                    count: group.tasks.length,
                    summary: this.getSummary(group.tasks),
                    children: this.groupTasks(group.tasks, otherFields, key),
                };
            });
    }

    makeTaskRows(tasks, path) {
        const ids = new Set(tasks.map((task) => task.id));
        const children = new Map();
        const roots = [];
        for (const task of tasks) {
            if (task.parentId && ids.has(task.parentId)) {
                if (!children.has(task.parentId)) {
                    children.set(task.parentId, []);
                }
                children.get(task.parentId).push(task);
            } else {
                roots.push(task);
            }
        }
        const byRank = (a, b) => this.order.get(a.id) - this.order.get(b.id);
        const makeRow = (task) => ({
            type: "task",
            key: `${path}/task:${task.id}`,
            task,
            children: (children.get(task.id) || []).sort(byRank).map(makeRow),
        });
        return roots.sort(byRank).map(makeRow);
    }

    /** Bar of a group: from its first task to its last one, with their mean progress. */
    getSummary(tasks) {
        let start = null;
        let end = null;
        let days = 0;
        let done = 0;
        for (const task of tasks) {
            if (task.barStart === null) {
                continue;
            }
            start = start === null ? task.barStart : Math.min(start, task.barStart);
            end = end === null ? task.barEnd : Math.max(end, task.barEnd);
            const duration = task.barEnd - task.barStart + 1;
            days += duration;
            done += duration * task.progress;
        }
        return start === null ? null : { start, end, progress: days ? done / days : 0 };
    }

    // ------------------------------------------------------------------
    // Changes
    // ------------------------------------------------------------------

    /**
     * @param {Object} task
     * @param {number|null} startDay null leaves the start date as it is
     * @param {number|null} endDay null leaves the deadline as it is
     * @param {boolean} shiftDependents
     * @returns {Promise<{previous: Object, shifted: number[]}>}
     */
    async setDates(task, startDay, endDay, shiftDependents) {
        const result = await this.orm.call(
            this.meta.resModel,
            "gantt_set_dates",
            [
                [task.id],
                startDay === null ? false : dayToString(startDay),
                endDay === null ? false : dayToString(endDay),
            ],
            { shift_dependents: shiftDependents }
        );
        await this.reload();
        return result;
    }

    async restoreDates(previous) {
        await this.orm.call(this.meta.resModel, "gantt_restore_dates", [previous]);
        await this.reload();
    }

    /** `successor` cannot start before `predecessor` is finished. */
    async addDependency(predecessor, successor, shiftDependents) {
        const { resModel } = this.meta;
        await this.orm.write(resModel, [successor.id], { depend_on_ids: [[4, predecessor.id]] });
        let result = { previous: {}, shifted: [] };
        if (shiftDependents) {
            result = await this.orm.call(resModel, "gantt_push_dependents", [[predecessor.id]]);
        }
        await this.reload();
        return result;
    }

    async removeDependency(predecessorId, successorId) {
        await this.orm.write(this.meta.resModel, [successorId], {
            depend_on_ids: [[3, predecessorId]],
        });
        await this.reload();
    }

    async moveMilestone(milestone, day) {
        await this.orm.write("project.milestone", [milestone.id], { deadline: dayToString(day) });
        await this.reload();
    }
}
