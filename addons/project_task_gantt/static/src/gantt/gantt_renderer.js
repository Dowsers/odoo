import { Component, onMounted, onPatched, onWillRender, onWillUnmount, useRef, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { formatDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { dayNumber, dayToDateTime, today, weekday } from "./gantt_dates";

/**
 * Zoom levels. `dayWidth` is the width of a day in pixels, `lead` the number
 * of days shown before the first bar, `minSpan` the least number of days on
 * the time axis.
 */
export const SCALES = {
    day: { dayWidth: 40, lead: 14, minSpan: 150 },
    week: { dayWidth: 18, lead: 30, minSpan: 300 },
    month: { dayWidth: 6, lead: 90, minSpan: 800 },
    year: { dayWidth: 2, lead: 180, minSpan: 2200 },
};
export const SCALE_KEYS = Object.keys(SCALES);

const ROW_HEIGHT = 36;
const HEADER_HEIGHT = 52;
const BAR_HEIGHT = 22;
// Only what is near the visible part of the chart is rendered: the window
// moves by steps of CHUNK_X pixels and CHUNK_ROWS rows.
const CHUNK_X = 600;
const CHUNK_ROWS = 15;
const DRAG_THRESHOLD = 4;
const MIN_LEFT_WIDTH = 160;
const MAX_LEFT_WIDTH = 720;
const MAX_EXTRA_DAYS = 3650;

const STATE_ICONS = {
    "02_changes_requested": "fa-exclamation-circle text-warning",
    "03_approved": "fa-thumbs-up text-success",
    "1_done": "fa-check-circle text-success",
    "1_canceled": "fa-times-circle text-danger",
    "04_waiting_normal": "fa-hourglass-o text-muted",
};

export class TaskGanttRenderer extends Component {
    static template = "project_task_gantt.Renderer";
    static props = {
        model: Object,
        ui: Object,
        viewState: Object,
        context: Object,
        savePreferences: Function,
    };

    setup() {
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.scrollerRef = useRef("scroller");
        this.gridRef = useRef("grid");
        this.ui = useState(this.props.ui);
        this.state = useState({
            collapsed: { ...this.props.viewState.collapsed },
            chunkX: 0,
            chunkY: 0,
            viewWidth: 1600,
            viewHeight: 900,
            extraDays: 0,
            drag: null,
            link: null,
        });
        this.rowHeight = ROW_HEIGHT;
        this.headerHeight = HEADER_HEIGHT;
        this.layout = null;
        this.pointer = null;
        this.anchor = null;
        this.lastZoom = 0;

        this.scales = [
            { key: "day", label: _t("Days") },
            { key: "week", label: _t("Weeks") },
            { key: "month", label: _t("Months") },
            { key: "year", label: _t("Year") },
        ];

        this.onWheel = this.onWheel.bind(this);
        onWillRender(() => {
            const previous = this.layout;
            this.layout = this.computeLayout();
            const scroller = this.scrollerRef.el;
            if (
                previous &&
                scroller &&
                !this.anchor &&
                (previous.rangeStart !== this.layout.rangeStart ||
                    previous.dayWidth !== this.layout.dayWidth)
            ) {
                // The time axis does not start on the same day any more (new
                // search, new dates): the chart stays on the dates it shows.
                const day = previous.rangeStart + scroller.scrollLeft / previous.dayWidth;
                this.anchor = { day, offset: 0 };
            }
        });
        onMounted(() => {
            const scroller = this.scrollerRef.el;
            scroller.addEventListener("wheel", this.onWheel, { passive: false });
            this.resizeObserver = new ResizeObserver(() => this.onResize());
            this.resizeObserver.observe(scroller);
            this.onResize();
            const { scrollLeft, scrollTop } = this.props.viewState;
            if (scrollLeft === undefined) {
                this.scrollToToday(false);
            } else {
                scroller.scrollTo(scrollLeft, scrollTop);
            }
            this.onScroll();
        });
        onPatched(() => {
            if (this.anchor) {
                // The day that was at this place of the chart stays there.
                const { day, offset } = this.anchor;
                this.anchor = null;
                const { rangeStart, dayWidth } = this.layout;
                this.scrollerRef.el.scrollLeft = (day - rangeStart) * dayWidth - offset;
                this.onScroll();
            }
        });
        onWillUnmount(() => {
            this.scrollerRef.el?.removeEventListener("wheel", this.onWheel);
            this.resizeObserver?.disconnect();
            this.stopPointer();
            this.closeUndo?.();
        });
    }

    get data() {
        return this.props.model.data;
    }

    // ------------------------------------------------------------------
    // Layout: everything the template draws, computed before each rendering
    // ------------------------------------------------------------------

    computeLayout() {
        const data = this.data;
        const scale = SCALES[this.ui.scale];
        const dayWidth = scale.dayWidth;
        const rangeStart = dayNumber(dayToDateTime(data.extent.min - scale.lead).startOf("month"));
        const rangeEnd = dayNumber(
            dayToDateTime(
                Math.max(data.extent.max + 2 * scale.lead, rangeStart + scale.minSpan) +
                    this.state.extraDays
            ).endOf("month")
        );
        const totalWidth = (rangeEnd - rangeStart + 1) * dayWidth;

        // Rows, without the children of the collapsed ones.
        const rows = [];
        const rowByTask = new Map();
        const visit = (nodes, level, defaults) => {
            for (const node of nodes) {
                const row = {
                    key: node.key,
                    type: node.type,
                    index: rows.length,
                    level,
                    node,
                    task: node.task,
                    hasChildren: node.children.length > 0,
                    isCollapsed: Boolean(this.state.collapsed[node.key]),
                    defaults,
                };
                rows.push(row);
                let childDefaults = defaults;
                if (node.type === "group") {
                    row.defaults = childDefaults = this.getGroupDefaults(node, defaults);
                } else if (!rowByTask.has(node.task.id)) {
                    rowByTask.set(node.task.id, row);
                }
                if (!row.isCollapsed) {
                    visit(node.children, level + 1, childDefaults);
                }
                row.span = rows.length - row.index;
            }
        };
        visit(data.tree, 0, {});

        // The window rendered.
        const { chunkX, chunkY, viewWidth, viewHeight } = this.state;
        const firstDay = rangeStart + Math.max(0, Math.floor(((chunkX - 1) * CHUNK_X) / dayWidth));
        const lastDay = Math.min(
            rangeEnd,
            rangeStart + Math.ceil(((chunkX + 2) * CHUNK_X + viewWidth) / dayWidth)
        );
        const firstRow = Math.max(0, (chunkY - 1) * CHUNK_ROWS);
        const lastRow = Math.min(
            rows.length - 1,
            (chunkY + 2) * CHUNK_ROWS + Math.ceil(viewHeight / ROW_HEIGHT)
        );
        const visibleRows = rows.slice(firstRow, lastRow + 1);

        const layout = {
            dayWidth,
            rangeStart,
            rangeEnd,
            totalWidth,
            bodyHeight: rows.length * ROW_HEIGHT,
            rows,
            rowByTask,
            visibleRows,
        };
        const now = today();
        layout.todayX =
            now >= rangeStart && now <= rangeEnd ? (now - rangeStart + 0.5) * dayWidth : null;
        Object.assign(layout, this.computeTimeAxis(layout, firstDay, lastDay));

        layout.bars = [];
        layout.summaries = [];
        layout.milestones = [];
        for (const row of visibleRows) {
            if (row.type === "task") {
                const bar = this.makeBar(layout, row);
                if (bar) {
                    layout.bars.push(bar);
                }
            } else {
                if (row.node.summary) {
                    const { start, end, progress } = row.node.summary;
                    layout.summaries.push({
                        key: row.key,
                        x: (start - rangeStart) * dayWidth,
                        y: row.index * ROW_HEIGHT,
                        width: (end - start + 1) * dayWidth,
                        progress: Math.round(progress * 100),
                    });
                }
                for (const milestone of data.milestones.get(row.node.projectId) || []) {
                    layout.milestones.push(this.makeMilestone(layout, row, milestone));
                }
            }
        }
        layout.arrows = this.computeArrows(layout, firstRow, lastRow);
        layout.linkLine = this.state.link ? this.makeLinkLine(this.state.link) : null;
        return layout;
    }

    /** Default values of a task created in a group (and in its parent groups). */
    getGroupDefaults(group, defaults) {
        if (group.value === false) {
            return defaults;
        }
        const field = this.props.model.meta.fields[group.fieldName];
        const isToMany = field.type === "many2many" || field.type === "one2many";
        return {
            ...defaults,
            [`default_${group.fieldName}`]: isToMany ? [group.value] : group.value,
        };
    }

    computeTimeAxis({ rangeStart, rangeEnd, dayWidth, totalWidth }, firstDay, lastDay) {
        const { holidays, nonWorkingWeekdays } = this.data;
        const scale = this.ui.scale;
        const now = today();
        const x = (day) => (day - rangeStart) * dayWidth;
        const clip = (cell) => {
            const left = Math.max(0, cell.x);
            const right = Math.min(totalWidth, cell.x + cell.width);
            return { ...cell, x: left, width: right - left };
        };
        const periods = (unit, format) => {
            const cells = [];
            let date = dayToDateTime(firstDay).startOf(unit);
            while (dayNumber(date) <= lastDay) {
                const start = dayNumber(date);
                const next = date.plus({ [`${unit}s`]: 1 });
                cells.push(
                    clip({
                        key: `${unit}${start}`,
                        x: x(start),
                        width: (dayNumber(next) - start) * dayWidth,
                        label: date.toFormat(format),
                        isStrong: unit === "year" || date.month === 1,
                    })
                );
                date = next;
            }
            return cells;
        };
        const isOff = (day) => nonWorkingWeekdays.has(weekday(day)) || holidays.has(day);

        let topCells;
        let bottomCells;
        if (scale === "day") {
            topCells = periods("month", "LLLL yyyy");
            bottomCells = [];
            for (let day = firstDay; day <= lastDay; day++) {
                bottomCells.push({
                    key: `day${day}`,
                    x: x(day),
                    width: dayWidth,
                    label: dayToDateTime(day).toFormat("ccccc d"),
                    isStrong: weekday(day) === 0,
                    isToday: day === now,
                    isOff: isOff(day),
                    tooltip: holidays.get(day) || "",
                });
            }
        } else if (scale === "week") {
            topCells = periods("month", "LLLL yyyy");
            bottomCells = [];
            for (let day = firstDay - weekday(firstDay); day <= lastDay; day += 7) {
                const date = dayToDateTime(day);
                bottomCells.push(
                    clip({
                        key: `week${day}`,
                        x: x(day),
                        width: 7 * dayWidth,
                        label: _t("W%(week)s · %(date)s", {
                            week: date.weekNumber,
                            date: date.toFormat("d LLL"),
                        }),
                        isToday: now >= day && now < day + 7,
                    })
                );
            }
        } else {
            topCells = periods("year", "yyyy");
            bottomCells = periods("month", scale === "month" ? "LLLL" : "LLL");
        }

        // Week-ends and public holidays, merged into bands of consecutive days.
        const shades = [];
        if (scale !== "year") {
            let start = null;
            for (let day = firstDay; day <= lastDay + 1; day++) {
                const off = day <= lastDay && isOff(day);
                if (off && start === null) {
                    start = day;
                } else if (!off && start !== null) {
                    shades.push({ key: start, x: x(start), width: (day - start) * dayWidth });
                    start = null;
                }
            }
        }
        const lines = bottomCells
            .filter((cell) => cell.x > 0)
            .map((cell) => ({ key: cell.key, x: cell.x, isStrong: cell.isStrong }));
        return { topCells, bottomCells, shades, lines };
    }

    /**
     * @returns {{start: number, end: number}|null} the days covered by the bar
     *  of a task, as it is being dragged if it is
     */
    getBarDays(task) {
        let start = task.barStart;
        let end = task.barEnd;
        const drag = this.state.drag;
        if (drag && drag.taskId === task.id) {
            if (drag.frozen) {
                ({ start, end } = drag.frozen);
            } else if (drag.isActive) {
                ({ start, end } = this.getDraggedDays(task, drag));
            }
        }
        return start === null ? null : { start, end };
    }

    getDraggedDays(task, drag) {
        const { barStart, barEnd } = task;
        switch (drag.type) {
            case "move":
                return { start: barStart + drag.delta, end: barEnd + drag.delta };
            case "start":
                return { start: Math.min(barStart + drag.delta, barEnd), end: barEnd };
            case "end":
                return { start: barStart, end: Math.max(barEnd + drag.delta, barStart) };
            default:
                // "draw": the bar of a task without dates
                return {
                    start: Math.min(drag.day0, drag.day1),
                    end: Math.max(drag.day0, drag.day1),
                };
        }
    }

    makeBar({ rangeStart, dayWidth }, row) {
        const task = row.task;
        const days = this.getBarDays(task);
        if (!days) {
            return null;
        }
        const drag = this.state.drag;
        const isDragged = Boolean(drag && drag.taskId === task.id && (drag.isActive || drag.frozen));
        const width = (days.end - days.start + 1) * dayWidth;
        const classes = [`o_tg_color_${task.color}`];
        if (task.state === "1_done") {
            classes.push("o_tg_done");
        } else if (task.state === "1_canceled") {
            classes.push("o_tg_canceled");
        } else if (task.isOverdue) {
            classes.push("o_tg_overdue");
        }
        if (!isDragged && task.start === null) {
            classes.push("o_tg_no_start");
        }
        if (!isDragged && task.end === null) {
            classes.push("o_tg_no_end");
        }
        if (isDragged) {
            classes.push("o_tg_dragged");
        }
        return {
            key: row.key,
            row,
            task,
            x: (days.start - rangeStart) * dayWidth,
            y: row.index * ROW_HEIGHT + (ROW_HEIGHT - BAR_HEIGHT) / 2,
            width,
            start: days.start,
            end: days.end,
            classes: classes.join(" "),
            progress: Math.round(task.progress * 100),
            // The name is written in the bar when it fits, after it otherwise.
            isLabelInside: width >= task.name.length * 7 + 20,
            dragLabel: isDragged ? this.formatDays(days.start, days.end) : "",
            // No tooltip in the way while something is dragged.
            tooltip: drag || this.state.link ? false : JSON.stringify(this.getTaskTooltip(task)),
        };
    }

    makeMilestone({ rangeStart, dayWidth }, row, milestone) {
        const drag = this.state.drag;
        let day = milestone.day;
        if (drag && drag.milestoneId === milestone.id) {
            day = drag.frozen ? drag.frozen.day : day + (drag.isActive ? drag.delta : 0);
        }
        let className = "o_tg_milestone_planned";
        if (milestone.isReached) {
            className = "o_tg_milestone_reached";
        } else if (milestone.isLate) {
            className = "o_tg_milestone_late";
        }
        return {
            key: `${row.key}/milestone:${milestone.id}`,
            milestone,
            row,
            x: (day - rangeStart + 0.5) * dayWidth,
            y: row.index * ROW_HEIGHT,
            lineHeight: row.span * ROW_HEIGHT,
            className,
            tooltip: _t("%(milestone)s: %(date)s", {
                milestone: milestone.name,
                date: formatDate(dayToDateTime(day)),
            }),
        };
    }

    /** The arrows of the dependencies that cross the rows rendered. */
    computeArrows({ rows, rowByTask, rangeStart, dayWidth }, firstRow, lastRow) {
        const arrows = [];
        const ends = new Map();
        const getEnds = (row) => {
            if (!ends.has(row.key)) {
                const days = this.getBarDays(row.task);
                ends.set(
                    row.key,
                    days && {
                        ...days,
                        left: (days.start - rangeStart) * dayWidth,
                        right: (days.end - rangeStart + 1) * dayWidth,
                        y: (row.index + 0.5) * ROW_HEIGHT,
                    }
                );
            }
            return ends.get(row.key);
        };
        for (const row of rows) {
            if (row.type !== "task" || rowByTask.get(row.task.id) !== row) {
                continue;
            }
            for (const predecessorId of row.task.dependOn) {
                const predecessorRow = rowByTask.get(predecessorId);
                if (
                    !predecessorRow ||
                    Math.max(row.index, predecessorRow.index) < firstRow ||
                    Math.min(row.index, predecessorRow.index) > lastRow
                ) {
                    continue;
                }
                const from = getEnds(predecessorRow);
                const to = getEnds(row);
                if (from && to) {
                    arrows.push(this.makeArrow(predecessorRow.task, row.task, from, to));
                }
            }
        }
        return arrows;
    }

    makeArrow(predecessor, successor, from, to) {
        const gap = 10;
        const points = [
            [from.right, from.y],
            [from.right + gap, from.y],
        ];
        if (to.left >= from.right + 2 * gap) {
            points.push([from.right + gap, to.y]);
        } else {
            // The successor starts before the end of its predecessor: the
            // arrow goes back between the two rows.
            const between = from.y + (to.y >= from.y ? 1 : -1) * (ROW_HEIGHT / 2);
            points.push([from.right + gap, between], [to.left - gap, between], [to.left - gap, to.y]);
        }
        points.push([to.left - 5, to.y]);
        return {
            key: `${predecessor.id}-${successor.id}`,
            predecessor,
            successor,
            isConflict: to.start <= from.end,
            ...this.makeSvgPath(points),
            head: true,
        };
    }

    makeLinkLine(link) {
        return this.makeSvgPath([
            [link.x1, link.y1],
            [link.x2, link.y2],
        ]);
    }

    /** A polyline in a box of its own size: no SVG as large as the whole chart. */
    makeSvgPath(points) {
        const pad = 8;
        const left = Math.min(...points.map(([x]) => x)) - pad;
        const top = Math.min(...points.map(([, y]) => y)) - pad;
        const width = Math.max(...points.map(([x]) => x)) + pad - left;
        const height = Math.max(...points.map(([, y]) => y)) + pad - top;
        const path = points
            .map(([x, y], index) => `${index ? "L" : "M"}${x - left},${y - top}`)
            .join(" ");
        const [endX, endY] = points[points.length - 1];
        const tipX = endX - left + 5;
        const tipY = endY - top;
        return {
            left,
            top,
            width,
            height,
            path,
            headPath: `M${tipX},${tipY} l-7,-4 v8 z`,
        };
    }

    // ------------------------------------------------------------------
    // Texts
    // ------------------------------------------------------------------

    formatDays(start, end) {
        const first = formatDate(dayToDateTime(start));
        if (start === end) {
            return first;
        }
        return _t("%(start)s → %(end)s (%(days)s days)", {
            start: first,
            end: formatDate(dayToDateTime(end)),
            days: end - start + 1,
        });
    }

    getTaskTooltip(task) {
        let dates;
        if (task.start !== null && task.end !== null) {
            dates = this.formatDays(task.start, task.end);
        } else if (task.end !== null) {
            dates = _t("Deadline: %s (no start date)", formatDate(dayToDateTime(task.end)));
        } else {
            dates = _t("Start: %s (no deadline)", formatDate(dayToDateTime(task.start)));
        }
        const blockedBy = task.dependOn
            .map((id) => this.data.taskById.get(id))
            .filter(Boolean)
            .map((predecessor) => predecessor.name);
        return {
            name: task.name,
            project: task.record.project_id ? task.record.project_id.display_name : "",
            dates,
            stage: task.stage,
            users: task.users.map((user) => user.display_name).join(", "),
            milestone: task.milestone ? task.milestone.display_name : "",
            progress: task.progress ? `${Math.round(task.progress * 100)} %` : "",
            blockedBy: blockedBy.join(", "),
            isOverdue: task.isOverdue,
        };
    }

    getStateIcon(task) {
        return STATE_ICONS[task.state] || "";
    }

    getAvatarUrl(user) {
        return `/web/image/res.users/${user.id}/avatar_128`;
    }

    // ------------------------------------------------------------------
    // Scrolling and zoom
    // ------------------------------------------------------------------

    onResize() {
        const scroller = this.scrollerRef.el;
        if (scroller && scroller.clientWidth) {
            this.state.viewWidth = scroller.clientWidth;
            this.state.viewHeight = scroller.clientHeight;
        }
    }

    onScroll() {
        const scroller = this.scrollerRef.el;
        if (!scroller) {
            return;
        }
        const { scrollLeft, scrollTop } = scroller;
        this.props.viewState.scrollLeft = scrollLeft;
        this.props.viewState.scrollTop = scrollTop;
        this.state.chunkX = Math.floor(scrollLeft / CHUNK_X);
        this.state.chunkY = Math.floor(scrollTop / (CHUNK_ROWS * ROW_HEIGHT));
        // The time axis grows when its end is reached.
        if (
            this.layout &&
            scrollLeft + scroller.clientWidth >= scroller.scrollWidth - 100 &&
            this.state.extraDays < MAX_EXTRA_DAYS
        ) {
            this.state.extraDays += Math.ceil(SCALES[this.ui.scale].minSpan / 2);
        }
    }

    scrollToToday(smooth) {
        const scroller = this.scrollerRef.el;
        const { rangeStart, dayWidth } = this.layout;
        const visibleWidth = scroller.clientWidth - this.ui.leftWidth;
        const left = Math.max(0, (today() - rangeStart) * dayWidth - visibleWidth * 0.3);
        scroller.scrollTo({ left, behavior: smooth ? "smooth" : "auto" });
    }

    /**
     * @param {string} scale
     * @param {number} [clientX] the position that must keep its date (the
     *  middle of the chart by default)
     */
    setScale(scale, clientX) {
        if (scale === this.ui.scale) {
            return;
        }
        const scroller = this.scrollerRef.el;
        const { rangeStart, dayWidth } = this.layout;
        const timelineLeft = scroller.getBoundingClientRect().left + this.ui.leftWidth;
        const offset =
            clientX === undefined
                ? (scroller.clientWidth - this.ui.leftWidth) / 2
                : clientX - timelineLeft;
        this.anchor = { day: rangeStart + (scroller.scrollLeft + offset) / dayWidth, offset };
        this.ui.scale = scale;
        this.props.savePreferences();
    }

    onWheel(ev) {
        if (!ev.ctrlKey) {
            return;
        }
        ev.preventDefault();
        const now = Date.now();
        if (now - this.lastZoom < 250) {
            return;
        }
        const index = SCALE_KEYS.indexOf(this.ui.scale) + (ev.deltaY > 0 ? 1 : -1);
        if (index >= 0 && index < SCALE_KEYS.length) {
            this.lastZoom = now;
            this.setScale(SCALE_KEYS[index], ev.clientX);
        }
    }

    // ------------------------------------------------------------------
    // Rows
    // ------------------------------------------------------------------

    toggleRow(row) {
        if (this.state.collapsed[row.key]) {
            delete this.state.collapsed[row.key];
        } else {
            this.state.collapsed[row.key] = true;
        }
        this.props.viewState.collapsed = { ...this.state.collapsed };
    }

    setAllCollapsed(collapsed) {
        const keys = {};
        if (collapsed) {
            const visit = (nodes) => {
                for (const node of nodes) {
                    if (node.type === "group") {
                        keys[node.key] = true;
                        visit(node.children);
                    }
                }
            };
            visit(this.data.tree);
        }
        this.state.collapsed = keys;
        this.props.viewState.collapsed = { ...keys };
    }

    toggleAutoShift() {
        this.ui.autoShift = !this.ui.autoShift;
        this.props.savePreferences();
    }

    onSplitterPointerDown(ev) {
        ev.preventDefault();
        const startX = ev.clientX;
        const startWidth = this.ui.leftWidth;
        this.startPointer(
            (moveEv) => {
                const width = startWidth + moveEv.clientX - startX;
                this.ui.leftWidth = Math.min(MAX_LEFT_WIDTH, Math.max(MIN_LEFT_WIDTH, width));
            },
            () => this.props.savePreferences()
        );
    }

    // ------------------------------------------------------------------
    // Pointer: one gesture at a time, followed on the window
    // ------------------------------------------------------------------

    startPointer(onMove, onEnd) {
        this.stopPointer();
        this.closeTooltip();
        const pointer = { clientX: 0, clientY: 0 };
        pointer.onMove = (ev) => {
            pointer.clientX = ev.clientX;
            pointer.clientY = ev.clientY;
            onMove(ev);
        };
        pointer.onUp = (ev) => {
            this.stopPointer();
            onEnd(ev);
        };
        pointer.onCancel = () => {
            this.stopPointer();
            this.state.drag = null;
            this.state.link = null;
        };
        window.addEventListener("pointermove", pointer.onMove);
        window.addEventListener("pointerup", pointer.onUp);
        window.addEventListener("pointercancel", pointer.onCancel);
        this.pointer = pointer;
        return pointer;
    }

    /** The tooltip service closes its tooltip when the pointer leaves the element. */
    closeTooltip() {
        for (const el of this.scrollerRef.el?.querySelectorAll(":hover") || []) {
            if (el.matches("[data-tooltip], [data-tooltip-template]")) {
                el.dispatchEvent(new MouseEvent("mouseleave"));
            }
        }
    }

    stopPointer() {
        const pointer = this.pointer;
        if (pointer) {
            window.removeEventListener("pointermove", pointer.onMove);
            window.removeEventListener("pointerup", pointer.onUp);
            window.removeEventListener("pointercancel", pointer.onCancel);
            browser.cancelAnimationFrame(pointer.frame);
            this.pointer = null;
        }
    }

    /** Position of the pointer on the time axis, in pixels. */
    getGridX(clientX) {
        return clientX - this.gridRef.el.getBoundingClientRect().left;
    }

    getDayAt(clientX) {
        const { rangeStart, rangeEnd, dayWidth } = this.layout;
        const day = rangeStart + Math.floor(this.getGridX(clientX) / dayWidth);
        return Math.min(rangeEnd, Math.max(rangeStart, day));
    }

    /**
     * Drag of a bar or of a milestone, by whole days. The chart scrolls when
     * the pointer is held near its left or right edge.
     */
    startDrag(ev, drag, onDrop, onClick) {
        ev.preventDefault();
        const startX = this.getGridX(ev.clientX);
        let hasMoved = false;
        this.state.drag = { ...drag, delta: 0, isActive: false };
        const update = (clientX) => {
            const distance = this.getGridX(clientX) - startX;
            if (!hasMoved && Math.abs(distance) < DRAG_THRESHOLD) {
                return;
            }
            hasMoved = true;
            const current = this.state.drag;
            const delta = Math.round(distance / this.layout.dayWidth);
            if (current.type === "draw") {
                current.day1 = this.getDayAt(clientX);
            }
            if (current.delta !== delta || !current.isActive) {
                current.delta = delta;
                current.isActive = true;
            }
        };
        const pointer = this.startPointer(
            (moveEv) => update(moveEv.clientX),
            () => {
                const dropped = this.state.drag;
                if (!hasMoved) {
                    this.state.drag = null;
                    onClick();
                } else if (dropped.delta || dropped.type === "draw") {
                    onDrop(dropped);
                } else {
                    this.state.drag = null;
                }
            }
        );
        pointer.clientX = ev.clientX;
        const autoScroll = () => {
            const scroller = this.scrollerRef.el;
            if (hasMoved && scroller) {
                const rect = scroller.getBoundingClientRect();
                const edge = 48;
                let step = 0;
                if (pointer.clientX > rect.right - edge) {
                    step = 16;
                } else if (pointer.clientX < rect.left + this.ui.leftWidth + edge) {
                    step = -16;
                }
                if (step) {
                    scroller.scrollLeft += step;
                    update(pointer.clientX);
                }
            }
            pointer.frame = browser.requestAnimationFrame(autoScroll);
        };
        pointer.frame = browser.requestAnimationFrame(autoScroll);
    }

    // ------------------------------------------------------------------
    // Tasks
    // ------------------------------------------------------------------

    onBarPointerDown(ev, bar) {
        if (ev.button !== 0) {
            return;
        }
        const task = bar.task;
        if (ev.target.closest(".o_tg_link_handle")) {
            this.startLink(ev, bar);
            return;
        }
        let type = "move";
        if (ev.target.closest(".o_tg_resize_start")) {
            type = "start";
        } else if (ev.target.closest(".o_tg_resize_end")) {
            type = "end";
        }
        this.startDrag(
            ev,
            { type, taskId: task.id },
            (drag) => {
                const days = this.getDraggedDays(task, drag);
                let start = days.start;
                let end = days.end;
                if (type === "move") {
                    // A task with a single date keeps a single date.
                    start = task.start === null ? null : start;
                    end = task.end === null ? null : end;
                }
                this.applyDates(task, start, end, days);
            },
            () => this.openTask(task)
        );
    }

    /** Draw the bar of a task that has no dates, on its row. */
    onRowPointerDown(ev, row) {
        if (ev.button !== 0 || row.type !== "task" || row.task.barStart !== null) {
            return;
        }
        const task = row.task;
        const day = this.getDayAt(ev.clientX);
        const plan = (drag) => {
            const days = this.getDraggedDays(task, drag);
            this.applyDates(task, days.start, days.end, days);
        };
        this.startDrag(ev, { type: "draw", taskId: task.id, day0: day, day1: day }, plan, () =>
            plan({ type: "draw", day0: day, day1: day })
        );
    }

    async applyDates(task, start, end, days) {
        // The bar stays where it was dropped until the chart is reloaded.
        this.state.drag = { taskId: task.id, frozen: days };
        try {
            const result = await this.props.model.setDates(task, start, end, this.ui.autoShift);
            this.offerUndo(result);
        } finally {
            this.state.drag = null;
        }
    }

    offerUndo({ previous, shifted }) {
        this.closeUndo?.();
        const message = shifted.length
            ? _t("Dates updated. Dependent tasks moved forward: %s.", shifted.length)
            : _t("Dates updated.");
        this.closeUndo = this.notification.add(message, {
            type: "success",
            buttons: [
                {
                    name: _t("Undo"),
                    icon: "fa-undo",
                    onClick: async () => {
                        this.closeUndo?.();
                        await this.props.model.restoreDates(previous);
                    },
                },
            ],
        });
    }

    openTask(task, defaults = {}) {
        this.dialog.add(
            FormViewDialog,
            {
                resModel: this.props.model.meta.resModel,
                resId: task ? task.id : false,
                title: task ? task.name : _t("New Task"),
                context: { ...this.props.context, ...defaults },
            },
            { onClose: () => this.props.model.reload() }
        );
    }

    // ------------------------------------------------------------------
    // Dependencies
    // ------------------------------------------------------------------

    startLink(ev, bar) {
        ev.preventDefault();
        const task = bar.task;
        const gridRect = () => this.gridRef.el.getBoundingClientRect();
        const origin = { x1: bar.x + bar.width, y1: bar.y + BAR_HEIGHT / 2 };
        this.state.link = { ...origin, x2: origin.x1, y2: origin.y1, taskId: task.id };
        this.startPointer(
            (moveEv) => {
                const rect = gridRect();
                this.state.link.x2 = moveEv.clientX - rect.left;
                this.state.link.y2 = moveEv.clientY - rect.top;
            },
            (upEv) => {
                this.state.link = null;
                // The link can be dropped on the bar of the task, or anywhere on its row.
                const target = document
                    .elementFromPoint(upEv.clientX, upEv.clientY)
                    ?.closest("[data-task-id]");
                const successor = target && this.data.taskById.get(Number(target.dataset.taskId));
                if (successor && successor.id !== task.id) {
                    this.addDependency(task, successor);
                }
            }
        );
    }

    async addDependency(predecessor, successor) {
        if (successor.dependOn.includes(predecessor.id)) {
            return;
        }
        if (!successor.allowDependencies) {
            this.notification.add(
                _t("The task dependencies are not enabled on the project of this task."),
                { type: "warning" }
            );
            return;
        }
        const result = await this.props.model.addDependency(
            predecessor,
            successor,
            this.ui.autoShift
        );
        if (result.shifted.length) {
            this.offerUndo(result);
        }
    }

    onArrowClick(arrow) {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Remove the dependency"),
            body: _t("\"%(successor)s\" will no longer wait for the end of \"%(predecessor)s\".", {
                successor: arrow.successor.name,
                predecessor: arrow.predecessor.name,
            }),
            confirmLabel: _t("Remove"),
            confirm: () =>
                this.props.model.removeDependency(arrow.predecessor.id, arrow.successor.id),
            cancel: () => {},
        });
    }

    // ------------------------------------------------------------------
    // Milestones
    // ------------------------------------------------------------------

    canAddMilestone(row) {
        return Boolean(
            row.node.projectId &&
                this.data.canEditMilestones &&
                this.props.model.meta.fields.allow_milestones
        );
    }

    onMilestonePointerDown(ev, item) {
        if (ev.button !== 0) {
            return;
        }
        const milestone = item.milestone;
        if (!this.data.canEditMilestones) {
            ev.preventDefault();
            this.openMilestone(milestone.id, milestone.projectId);
            return;
        }
        this.startDrag(
            ev,
            { type: "milestone", milestoneId: milestone.id },
            async (drag) => {
                const day = milestone.day + drag.delta;
                this.state.drag = { milestoneId: milestone.id, frozen: { day } };
                try {
                    await this.props.model.moveMilestone(milestone, day);
                } finally {
                    this.state.drag = null;
                }
            },
            () => this.openMilestone(milestone.id, milestone.projectId)
        );
    }

    openMilestone(milestoneId, projectId) {
        this.dialog.add(
            FormViewDialog,
            {
                resModel: "project.milestone",
                resId: milestoneId,
                title: _t("Milestone"),
                context: { default_project_id: projectId },
            },
            { onClose: () => this.props.model.reload() }
        );
    }
}
