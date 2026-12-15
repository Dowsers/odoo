import { Component, onMounted, onPatched, onWillRender, onWillUnmount, useRef, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import {
    TEAM_ARRANGED_GAP,
    circleAt,
    makeArrow,
    makeLinkLine,
    moveOut,
    placeLabels,
    placeTeams,
    spreadCircles,
    teamNameCircles,
} from "./requirement_map_layout";

const DRAG_THRESHOLD = 4;
const MIN_ZOOM = 0.2;
const MAX_ZOOM = 3;
const FIT_MAX_ZOOM = 1.25;
const ZOOM_STEP = 1.2;
const NO_TEAM = "none";
// Colours given to the teams that have none (classes o_rm_color_1 to 11).
const TEAM_COLORS = 11;
const LABEL_LENGTH = 28;
const MAX_LABEL_SCALE = 1.8;

function clamp(value, min, max) {
    return Math.max(min, Math.min(max, value));
}

function shorten(text, length) {
    return text.length > length ? text.slice(0, length - 1).trimEnd() + "…" : text;
}

export class RequirementMapRenderer extends Component {
    static template = "project_requirement_map.Renderer";
    static props = {
        model: Object,
        ui: Object,
        viewState: Object,
        context: Object,
        savePreferences: Function,
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.viewportRef = useRef("viewport");
        this.canvasRef = useRef("canvas");
        this.ui = useState(this.props.ui);
        this.state = useState({
            selection: this.props.viewState.selection || null,
            drag: null,
            link: null,
            // Set while an administrator places the teams: { positions, version, isDirty, ... }
            arrange: null,
        });
        // Position and zoom of the map. Not reactive: moving the map only
        // changes the transform of the canvas, nothing is drawn again.
        this.view = { x: 0, y: 0, k: 1, ...this.props.viewState.view };
        // The map fills the screen until the user zooms or moves it.
        this.autoFit = this.props.viewState.autoFit ?? true;
        this.fitOnce = false;
        this.map = null;
        this.pointer = null;

        this.levels = [
            { key: "projects", label: _t("Projects") },
            { key: "teams", label: _t("Teams") },
        ];
        this.sizes = [
            { key: "open", label: _t("Open tasks") },
            { key: "all", label: _t("All tasks") },
        ];
        this.stateLabels = {
            todo: _t("To Do"),
            in_progress: _t("In Progress"),
            done: _t("Satisfied"),
        };

        this.onWheel = this.onWheel.bind(this);
        onWillRender(() => {
            const arrange = this.state.arrange;
            const key = [
                this.data.stamp,
                this.ui.level,
                this.ui.size,
                this.ui.showDone,
                arrange ? `arrange${arrange.version}` : "",
            ].join("|");
            if (!this.map || this.map.key !== key) {
                const previous = this.map;
                this.map = this.buildMap(key);
                if (this.fitOnce || (this.autoFit && !arrange)) {
                    this.fitOnce = false;
                    this.fit();
                } else if (previous && !arrange) {
                    // The middle of the map stays where it was on the screen.
                    this.view.x += (previous.left + previous.width / 2 - this.map.left - this.map.width / 2) * this.view.k;
                    this.view.y += (previous.top + previous.height / 2 - this.map.top - this.map.height / 2) * this.view.k;
                }
                // While the teams are being arranged, they stay where the administrator puts them.
            }
            this.decorate();
        });
        onMounted(() => {
            const viewport = this.viewportRef.el;
            viewport.addEventListener("wheel", this.onWheel, { passive: false });
            this.resizeObserver = new ResizeObserver(() => {
                if (this.autoFit && !this.state.arrange) {
                    this.fit();
                    this.applyView();
                }
            });
            this.resizeObserver.observe(viewport);
            if (this.autoFit) {
                this.fit();
            }
            this.applyView();
        });
        // The canvas is also moved without drawing: what is drawn must agree with it.
        onPatched(() => this.applyView());
        onWillUnmount(() => {
            this.viewportRef.el?.removeEventListener("wheel", this.onWheel);
            this.resizeObserver?.disconnect();
            this.stopPointer();
            this.closeUndo?.();
        });
    }

    get data() {
        return this.props.model.data;
    }

    get showProjects() {
        return this.ui.level === "projects";
    }

    // ------------------------------------------------------------------
    // The map: teams, projects and arrows, placed once per reading of the data
    // ------------------------------------------------------------------

    buildMap(key) {
        const { projects, departments, requirements } = this.data;
        const showProjects = this.showProjects;
        const teams = [];
        const teamByKey = new Map();
        const addTeam = (teamKey, id, name, color) => {
            const team = {
                key: teamKey,
                id,
                name,
                color,
                projects: [],
                value: 0,
                openTasks: 0,
                tasks: 0,
                internal: 0,
                isLast: id === false,
                x: 0,
                y: 0,
                r: 0,
            };
            teams.push(team);
            teamByKey.set(teamKey, team);
            return team;
        };
        departments.forEach((department, index) =>
            addTeam(`d${department.id}`, department.id, department.name, department.color || (index % TEAM_COLORS) + 1)
        );

        const bubbles = [];
        const bubbleById = new Map();
        for (const project of projects) {
            let team = teamByKey.get(project.departmentId ? `d${project.departmentId}` : NO_TEAM);
            if (!team) {
                team = project.departmentId
                    ? addTeam(`d${project.departmentId}`, project.departmentId, project.departmentName, (teams.length % TEAM_COLORS) + 1)
                    : addTeam(NO_TEAM, false, _t("No Team"), 0);
            }
            const bubble = {
                key: `p${project.id}`,
                id: project.id,
                name: project.name,
                project,
                team,
                value: this.ui.size === "open" ? project.openTasks : project.tasks,
                x: 0,
                y: 0,
                r: 0,
            };
            team.projects.push(bubble);
            team.value += bubble.value;
            team.openTasks += project.openTasks;
            team.tasks += project.tasks;
            bubbles.push(bubble);
            bubbleById.set(project.id, bubble);
        }
        for (const team of teams) {
            team.count = team.projects.length;
        }
        // Teams without projects are only useful to drop a project in them.
        const shownTeams = teams.filter((team) => team.count || (showProjects && team.id));
        const arrange = this.state.arrange;
        const { left, top, width, height } = placeTeams(shownTeams, {
            showProjects,
            positions: arrange ? arrange.positions : this.data.layout,
            exact: Boolean(arrange),
        });

        // One arrow per pair of bubbles, whatever the number of requirements.
        const shown = requirements.filter(
            (requirement) =>
                (this.ui.showDone || requirement.state !== "done") &&
                bubbleById.has(requirement.sourceId) &&
                bubbleById.has(requirement.targetId)
        );
        const arrowByKey = new Map();
        for (const requirement of shown) {
            const source = bubbleById.get(requirement.sourceId);
            const target = bubbleById.get(requirement.targetId);
            const from = showProjects ? source : source.team;
            const to = showProjects ? target : target.team;
            if (from === to) {
                from.internal += 1;
                continue;
            }
            const arrowKey = `${from.key}>${to.key}`;
            if (!arrowByKey.has(arrowKey)) {
                arrowByKey.set(arrowKey, { key: arrowKey, from, to, requirements: [] });
            }
            arrowByKey.get(arrowKey).requirements.push(requirement);
        }
        const arrows = [...arrowByKey.values()];
        for (const arrow of arrows) {
            const count = arrow.requirements.length;
            const states = new Set(arrow.requirements.map((requirement) => requirement.state));
            arrow.count = count;
            arrow.state = states.has("todo") ? "todo" : states.has("in_progress") ? "in_progress" : "done";
            arrow.width = Math.min(2 + (count - 1) * 0.8, 6);
            arrow.label =
                count === 1 ? shorten(arrow.requirements[0].name, LABEL_LENGTH) : _t("%s requirements", count);
            Object.assign(arrow, makeArrow(arrow.from, arrow.to, arrow.width));
            arrow.tooltip = JSON.stringify({
                from: arrow.from.name,
                to: arrow.to.name,
                requirements: arrow.requirements.map((requirement) => ({
                    name: requirement.name,
                    state: this.stateLabels[requirement.state],
                })),
            });
        }
        // The labels keep their size on the screen: on the map, they take more room when it is shown small.
        const labelScale = clamp(1 / this.getFitZoom(width, height), 1, MAX_LABEL_SCALE);
        placeLabels(
            arrows,
            showProjects ? [...bubbles, ...teamNameCircles(shownTeams, labelScale)] : shownTeams,
            labelScale
        );

        for (const team of shownTeams) {
            team.style = `left:${team.x - team.r}px;top:${team.y - team.r}px;width:${2 * team.r}px;height:${2 * team.r}px;`;
            team.summary = [_t("Projects: %s", team.count), _t("Open tasks: %s", team.openTasks)];
            if (team.internal) {
                team.summary.push(_t("Requirements inside the team: %s", team.internal));
            }
        }
        for (const bubble of bubbles) {
            bubble.style = `left:${bubble.x - bubble.r}px;top:${bubble.y - bubble.r}px;width:${2 * bubble.r}px;height:${2 * bubble.r}px;`;
            bubble.tooltip = JSON.stringify({
                name: bubble.name,
                team: bubble.team.id ? bubble.team.name : "",
                manager: bubble.project.manager,
                openTasks: bubble.project.openTasks,
                tasks: bubble.project.tasks,
            });
        }
        return {
            key,
            left,
            top,
            width,
            height,
            teams: shownTeams,
            teamByKey,
            bubbles: showProjects ? bubbles : [],
            bubbleById,
            arrows,
            arrowByKey,
            requirements: shown,
        };
    }

    /** What depends on the selection and on the gesture in progress. */
    decorate() {
        const map = this.map;
        const selection = this.getSelection();
        let highlight = null;
        if (selection) {
            highlight = new Set();
            const add = (arrow) => {
                highlight.add(arrow.key);
                highlight.add(arrow.from.key);
                highlight.add(arrow.to.key);
            };
            if (selection.type === "pair") {
                add(selection.arrow);
            } else if (selection.type === "project") {
                highlight.add(selection.bubble.key);
                highlight.add(selection.bubble.team.key);
                for (const arrow of map.arrows) {
                    if (arrow.from === selection.bubble || arrow.to === selection.bubble) {
                        add(arrow);
                    }
                }
            } else {
                const team = selection.team;
                highlight.add(team.key);
                for (const bubble of team.projects) {
                    highlight.add(bubble.key);
                }
                for (const arrow of map.arrows) {
                    if ([arrow.from, arrow.from.team, arrow.to, arrow.to.team].includes(team)) {
                        add(arrow);
                    }
                }
            }
        }
        this.selection = selection;
        this.highlight = highlight;
        this.panel = selection ? this.makePanel(selection) : null;

        const { drag, link } = this.state;
        this.linkLine = null;
        if (link) {
            const source = map.bubbleById.get(link.sourceId);
            this.linkLine = source && makeLinkLine(source, link);
        }
        this.dropTeamKey = null;
        if (drag && drag.isActive) {
            const bubble = map.bubbleById.get(drag.projectId);
            if (bubble && drag.teamKey && drag.teamKey !== bubble.team.key) {
                this.dropTeamKey = drag.teamKey;
            }
        }
    }

    /** The selection, if what it points to is still on the map. */
    getSelection() {
        const selection = this.state.selection;
        const map = this.map;
        if (!selection) {
            return null;
        }
        if (selection.type === "project") {
            const bubble = this.showProjects && map.bubbleById.get(selection.id);
            return bubble ? { type: "project", bubble } : null;
        }
        if (selection.type === "team") {
            const team = map.teamByKey.get(selection.key);
            return team && map.teams.includes(team) ? { type: "team", team } : null;
        }
        const arrow = map.arrowByKey.get(selection.key);
        return arrow ? { type: "pair", arrow } : null;
    }

    isDimmed(key) {
        return Boolean(this.highlight && !this.highlight.has(key));
    }

    getBubbleStyle(bubble) {
        const drag = this.state.drag;
        if (drag && drag.isActive && drag.projectId === bubble.id) {
            return `${bubble.style}transform:translate(${drag.dx}px,${drag.dy}px);`;
        }
        return bubble.style;
    }

    get canvasStyle() {
        return `width:${this.map.width}px;height:${this.map.height}px;transform:${this.transform};--rm-label-scale:${this.labelScale};`;
    }

    /** The layer of the arrows covers the map, wherever the teams have been put. */
    get arrowsStyle() {
        return `left:${this.map.left}px;top:${this.map.top}px;`;
    }

    get arrowsViewBox() {
        const { left, top, width, height } = this.map;
        return `${left} ${top} ${width} ${height}`;
    }

    /** The labels keep a readable size when the map is zoomed out. */
    get labelScale() {
        return Math.round(clamp(1 / this.view.k, 1, MAX_LABEL_SCALE) * 100) / 100;
    }

    get transform() {
        const { x, y, k } = this.view;
        return `translate(${Math.round(x)}px,${Math.round(y)}px) scale(${Math.round(k * 1000) / 1000})`;
    }

    // ------------------------------------------------------------------
    // Side panel: the requirements of what is selected
    // ------------------------------------------------------------------

    makePanel(selection) {
        const map = this.map;
        const nameOf = (projectId) => map.bubbleById.get(projectId).name;
        const teamOf = (projectId) => map.bubbleById.get(projectId).team;
        const item = (requirement, line) => ({
            id: requirement.id,
            name: requirement.name,
            state: requirement.state,
            stateLabel: this.stateLabels[requirement.state],
            line,
            tasks: requirement.taskCount ? `${requirement.closedTaskCount}/${requirement.taskCount}` : "",
        });
        const between = (requirement) => `${nameOf(requirement.sourceId)} → ${nameOf(requirement.targetId)}`;
        if (selection.type === "project") {
            const { bubble } = selection;
            const project = bubble.project;
            return {
                type: "project",
                title: project.name,
                subtitle: bubble.team.id ? bubble.team.name : _t("No Team"),
                project,
                tasks: _t("Open tasks: %(open)s out of %(total)s", { open: project.openTasks, total: project.tasks }),
                sections: [
                    {
                        title: _t("This project needs"),
                        empty: _t("Nothing is asked to another project."),
                        items: map.requirements
                            .filter((requirement) => requirement.sourceId === project.id)
                            .map((requirement) => item(requirement, _t("from %s", nameOf(requirement.targetId)))),
                    },
                    {
                        title: _t("Expected from this project"),
                        empty: _t("No other project is waiting for something."),
                        items: map.requirements
                            .filter((requirement) => requirement.targetId === project.id)
                            .map((requirement) => item(requirement, _t("for %s", nameOf(requirement.sourceId)))),
                    },
                ],
            };
        }
        if (selection.type === "team") {
            const { team } = selection;
            const outgoing = [];
            const incoming = [];
            const internal = [];
            for (const requirement of map.requirements) {
                const isSource = teamOf(requirement.sourceId) === team;
                const isTarget = teamOf(requirement.targetId) === team;
                if (isSource && isTarget) {
                    internal.push(item(requirement, between(requirement)));
                } else if (isSource) {
                    outgoing.push(item(requirement, between(requirement)));
                } else if (isTarget) {
                    incoming.push(item(requirement, between(requirement)));
                }
            }
            const sections = [
                {
                    title: _t("This team needs"),
                    empty: _t("Nothing is asked to another team."),
                    items: outgoing,
                },
                {
                    title: _t("Expected from this team"),
                    empty: _t("No other team is waiting for something."),
                    items: incoming,
                },
            ];
            if (internal.length) {
                sections.push({ title: _t("Inside the team"), empty: "", items: internal });
            }
            return {
                type: "team",
                title: team.name,
                subtitle: _t("Projects: %(projects)s. Open tasks: %(open)s out of %(total)s.", {
                    projects: team.count,
                    open: team.openTasks,
                    total: team.tasks,
                }),
                sections,
            };
        }
        const { arrow } = selection;
        return {
            type: "pair",
            title: `${arrow.from.name} → ${arrow.to.name}`,
            subtitle: _t("%(from)s needs from %(to)s", { from: arrow.from.name, to: arrow.to.name }),
            sections: [
                {
                    title: _t("Requirements"),
                    empty: "",
                    items: arrow.requirements.map((requirement) =>
                        item(requirement, this.showProjects ? "" : between(requirement))
                    ),
                },
            ],
        };
    }

    select(selection) {
        this.state.selection = selection;
        this.props.viewState.selection = selection;
    }

    // ------------------------------------------------------------------
    // Toolbar
    // ------------------------------------------------------------------

    setLevel(level) {
        if (this.ui.level !== level) {
            this.ui.level = level;
            this.props.savePreferences();
            this.select(null);
            this.resetView();
        }
    }

    setSize(size) {
        if (this.ui.size !== size) {
            this.ui.size = size;
            this.props.savePreferences();
        }
    }

    toggleDone() {
        this.ui.showDone = !this.ui.showDone;
        this.props.savePreferences();
    }

    // ------------------------------------------------------------------
    // Zoom and position
    // ------------------------------------------------------------------

    /** Zoom that shows a whole map of this size; before the map is on the screen, about that. */
    getFitZoom(width, height) {
        const viewport = this.viewportRef.el;
        const clientWidth = (viewport && viewport.clientWidth) || window.innerWidth;
        const clientHeight = (viewport && viewport.clientHeight) || Math.max(window.innerHeight - 190, 200);
        return clamp(Math.min(clientWidth / width, clientHeight / height), MIN_ZOOM, FIT_MAX_ZOOM);
    }

    /** Zoom and position that show the whole map. */
    fit() {
        const viewport = this.viewportRef.el;
        if (!viewport || !this.map || !viewport.clientWidth || !viewport.clientHeight) {
            return;
        }
        const { clientWidth, clientHeight } = viewport;
        const k = this.getFitZoom(this.map.width, this.map.height);
        this.view.k = k;
        this.view.x = (clientWidth - this.map.width * k) / 2 - this.map.left * k;
        this.view.y = (clientHeight - this.map.height * k) / 2 - this.map.top * k;
    }

    applyView() {
        if (this.canvasRef.el) {
            this.canvasRef.el.style.transform = this.transform;
            this.canvasRef.el.style.setProperty("--rm-label-scale", this.labelScale);
        }
        Object.assign(this.props.viewState, { view: { ...this.view }, autoFit: this.autoFit });
    }

    resetView() {
        this.autoFit = true;
        this.fit();
        this.applyView();
    }

    zoomAt(clientX, clientY, factor) {
        const rect = this.viewportRef.el.getBoundingClientRect();
        const k = clamp(this.view.k * factor, MIN_ZOOM, MAX_ZOOM);
        const px = clientX - rect.left;
        const py = clientY - rect.top;
        // The point of the map under the pointer does not move.
        this.view.x = px - ((px - this.view.x) / this.view.k) * k;
        this.view.y = py - ((py - this.view.y) / this.view.k) * k;
        this.view.k = k;
        this.autoFit = false;
        this.applyView();
    }

    zoom(factor) {
        const rect = this.viewportRef.el.getBoundingClientRect();
        this.zoomAt(rect.left + rect.width / 2, rect.top + rect.height / 2, factor);
    }

    zoomIn() {
        this.zoom(ZOOM_STEP);
    }

    zoomOut() {
        this.zoom(1 / ZOOM_STEP);
    }

    onWheel(ev) {
        ev.preventDefault();
        if (ev.deltaY) {
            this.zoomAt(ev.clientX, ev.clientY, ev.deltaY < 0 ? ZOOM_STEP : 1 / ZOOM_STEP);
        }
    }

    /** Position on the map of a point of the screen. */
    toMap(clientX, clientY) {
        const rect = this.viewportRef.el.getBoundingClientRect();
        return {
            x: (clientX - rect.left - this.view.x) / this.view.k,
            y: (clientY - rect.top - this.view.y) / this.view.k,
        };
    }

    // ------------------------------------------------------------------
    // Pointer gestures
    // ------------------------------------------------------------------

    startPointer(onMove, onEnd) {
        this.stopPointer();
        this.closeTooltip();
        const pointer = {
            onMove,
            onUp: (ev) => {
                this.stopPointer();
                onEnd(ev);
            },
            onCancel: () => {
                this.stopPointer();
                this.state.drag = null;
                this.state.link = null;
                if (this.state.arrange) {
                    this.state.arrange.teamKey = null;
                }
            },
        };
        window.addEventListener("pointermove", pointer.onMove);
        window.addEventListener("pointerup", pointer.onUp);
        window.addEventListener("pointercancel", pointer.onCancel);
        this.pointer = pointer;
    }

    stopPointer() {
        const pointer = this.pointer;
        if (pointer) {
            window.removeEventListener("pointermove", pointer.onMove);
            window.removeEventListener("pointerup", pointer.onUp);
            window.removeEventListener("pointercancel", pointer.onCancel);
            this.viewportRef.el?.classList.remove("o_rm_panning");
            this.pointer = null;
        }
    }

    /** The tooltip service closes its tooltip when the pointer leaves the element. */
    closeTooltip() {
        for (const el of this.viewportRef.el?.querySelectorAll(":hover") || []) {
            if (el.matches("[data-tooltip], [data-tooltip-template]")) {
                el.dispatchEvent(new MouseEvent("mouseleave"));
            }
        }
    }

    /** Background: drag to move the map, click to select a team or nothing. */
    onViewportPointerDown(ev) {
        if (ev.button !== 0) {
            return;
        }
        ev.preventDefault();
        const start = { clientX: ev.clientX, clientY: ev.clientY, x: this.view.x, y: this.view.y };
        const team = circleAt(this.map.teams, this.toMap(ev.clientX, ev.clientY));
        if (this.state.arrange) {
            // The label of a team sticks out of its circle.
            const el = ev.target.closest?.(".o_rm_team");
            const moved = (el && this.map.teams.find((other) => other.key === el.dataset.teamKey)) || team;
            if (moved) {
                this.startTeamDrag(ev, moved);
                return;
            }
        }
        let hasMoved = false;
        this.startPointer(
            (moveEv) => {
                const dx = moveEv.clientX - start.clientX;
                const dy = moveEv.clientY - start.clientY;
                if (!hasMoved && Math.hypot(dx, dy) < DRAG_THRESHOLD) {
                    return;
                }
                if (!hasMoved) {
                    hasMoved = true;
                    this.viewportRef.el.classList.add("o_rm_panning");
                }
                this.view.x = start.x + dx;
                this.view.y = start.y + dy;
                this.autoFit = false;
                this.applyView();
            },
            () => {
                if (!hasMoved && !this.state.arrange) {
                    this.select(team ? { type: "team", key: team.key } : null);
                }
            }
        );
    }

    /** Project: drag to another team, click to select. */
    onBubblePointerDown(ev, bubble) {
        if (ev.button !== 0) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        if (this.state.arrange) {
            // While the teams are arranged, a project moves with its team.
            this.startTeamDrag(ev, bubble.team);
            return;
        }
        const start = { clientX: ev.clientX, clientY: ev.clientY };
        this.state.drag = { projectId: bubble.id, dx: 0, dy: 0, teamKey: null, isActive: false };
        this.startPointer(
            (moveEv) => {
                const drag = this.state.drag;
                const dx = moveEv.clientX - start.clientX;
                const dy = moveEv.clientY - start.clientY;
                if (!drag || !this.data.canEditProjects || (!drag.isActive && Math.hypot(dx, dy) < DRAG_THRESHOLD)) {
                    return;
                }
                const team = circleAt(this.map.teams, this.toMap(moveEv.clientX, moveEv.clientY));
                Object.assign(drag, {
                    dx: Math.round(dx / this.view.k),
                    dy: Math.round(dy / this.view.k),
                    teamKey: team ? team.key : null,
                    isActive: true,
                });
            },
            () => {
                const drag = this.state.drag;
                if (!drag || !drag.isActive) {
                    this.state.drag = null;
                    this.select({ type: "project", id: bubble.id });
                    return;
                }
                const team = drag.teamKey && this.map.teamByKey.get(drag.teamKey);
                if (team && team !== bubble.team) {
                    this.changeTeam(bubble, team);
                } else {
                    this.state.drag = null;
                }
            }
        );
    }

    async changeTeam(bubble, team) {
        const project = bubble.project;
        const previous = project.departmentId;
        try {
            // The bubble stays where it was dropped until the map is drawn again.
            await this.props.model.setDepartment(project.id, team.id);
        } finally {
            this.state.drag = null;
        }
        this.closeUndo?.();
        const message = team.id
            ? _t('"%(project)s" is now a project of the team "%(team)s".', { project: project.name, team: team.name })
            : _t('"%(project)s" no longer has a team.', { project: project.name });
        this.closeUndo = this.notification.add(message, {
            type: "success",
            buttons: [
                {
                    name: _t("Undo"),
                    icon: "fa-undo",
                    onClick: async () => {
                        this.closeUndo?.();
                        await this.props.model.setDepartment(project.id, previous);
                    },
                },
            ],
        });
    }

    /** Handle of a project: drag to the project that must answer the requirement. */
    onLinkPointerDown(ev, bubble) {
        if (ev.button !== 0 || this.state.arrange) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        const targetAt = (pointerEv) =>
            circleAt(this.map.bubbles, this.toMap(pointerEv.clientX, pointerEv.clientY), bubble);
        this.state.link = { sourceId: bubble.id, targetId: null, ...this.toMap(ev.clientX, ev.clientY) };
        this.startPointer(
            (moveEv) => {
                const target = targetAt(moveEv);
                Object.assign(this.state.link, this.toMap(moveEv.clientX, moveEv.clientY), {
                    targetId: target ? target.id : null,
                });
            },
            (upEv) => {
                this.state.link = null;
                const target = targetAt(upEv);
                if (target) {
                    this.openRequirement(null, {
                        default_project_id: bubble.id,
                        default_target_project_id: target.id,
                    });
                }
            }
        );
    }

    onArrowClick(arrow) {
        if (this.state.arrange) {
            return;
        }
        if (arrow.count === 1) {
            this.openRequirement(arrow.requirements[0]);
        } else {
            this.select({ type: "pair", key: arrow.key });
        }
    }

    // ------------------------------------------------------------------
    // Arranging the teams: the map every user sees (Project administrators)
    // ------------------------------------------------------------------

    /** Where the teams are now, as it is saved. */
    getTeamPositions() {
        return Object.fromEntries(
            this.map.teams.map((team) => [team.key, [Math.round(team.x), Math.round(team.y)]])
        );
    }

    startArranging() {
        this.select(null);
        this.state.arrange = {
            positions: this.getTeamPositions(),
            // Changes with every move: the map is drawn again.
            version: 0,
            isDirty: false,
            // The administrator gave the placement back to the map.
            isAutomatic: false,
            // Team that is being moved.
            teamKey: null,
            isSaving: false,
        };
    }

    leaveArranging() {
        this.stopPointer();
        this.state.arrange = null;
        this.autoFit = true;
    }

    /** The map places the teams by itself again (for every user once it is saved). */
    useAutomaticLayout() {
        Object.assign(this.state.arrange, { positions: {}, isAutomatic: true, isDirty: true });
        this.state.arrange.version++;
        this.fitOnce = true;
    }

    async saveArrangement() {
        const arrange = this.state.arrange;
        if (!arrange || !arrange.isDirty || arrange.isSaving) {
            return;
        }
        const isAutomatic = arrange.isAutomatic;
        arrange.isSaving = true;
        try {
            await this.props.model.saveLayout(isAutomatic ? false : this.getTeamPositions());
        } finally {
            arrange.isSaving = false;
        }
        this.leaveArranging();
        this.notification.add(
            isAutomatic
                ? _t("The map places the teams by itself again, for every user.")
                : _t("The teams are now placed this way on the map of every user."),
            { type: "success" }
        );
    }

    /** Arranging: drag a team where it must be. Its projects and its arrows follow. */
    startTeamDrag(ev, team) {
        ev.preventDefault();
        const arrange = this.state.arrange;
        const start = { clientX: ev.clientX, clientY: ev.clientY, x: team.x, y: team.y };
        let hasMoved = false;
        this.startPointer(
            (moveEv) => {
                const dx = moveEv.clientX - start.clientX;
                const dy = moveEv.clientY - start.clientY;
                if (!hasMoved && Math.hypot(dx, dy) < DRAG_THRESHOLD) {
                    return;
                }
                if (!hasMoved) {
                    hasMoved = true;
                    // From now on every team stays where it is on the screen.
                    Object.assign(arrange, {
                        positions: this.getTeamPositions(),
                        isAutomatic: false,
                        isDirty: true,
                        teamKey: team.key,
                    });
                }
                arrange.positions[team.key] = [
                    Math.round(start.x + dx / this.view.k),
                    Math.round(start.y + dy / this.view.k),
                ];
                arrange.version++;
            },
            () => {
                if (!hasMoved) {
                    return;
                }
                // A team dropped on another one moves out of it. One more pixel than the
                // least gap: the positions are saved as whole numbers.
                const gap = TEAM_ARRANGED_GAP + 1;
                const circles = this.map.teams.map((other) => {
                    const [x, y] = arrange.positions[other.key] || [other.x, other.y];
                    return { key: other.key, x, y, r: other.r };
                });
                const dropped = circles.find((circle) => circle.key === team.key);
                if (dropped) {
                    moveOut(
                        dropped,
                        circles.filter((circle) => circle !== dropped),
                        gap
                    );
                }
                spreadCircles(circles, gap);
                arrange.positions = Object.fromEntries(
                    circles.map((circle) => [circle.key, [Math.round(circle.x), Math.round(circle.y)]])
                );
                arrange.teamKey = null;
                arrange.version++;
            }
        );
    }

    // ------------------------------------------------------------------
    // Records
    // ------------------------------------------------------------------

    openRequirement(requirement, defaults = {}) {
        this.dialog.add(
            FormViewDialog,
            {
                resModel: "project.requirement",
                resId: requirement ? requirement.id : false,
                title: requirement ? requirement.name : _t("New Requirement"),
                context: defaults,
                preventCreate: !this.data.canEditRequirements,
                preventEdit: !this.data.canEditRequirements,
            },
            { onClose: () => this.props.model.reload() }
        );
    }

    openProject(project) {
        this.dialog.add(
            FormViewDialog,
            {
                resModel: "project.project",
                resId: project.id,
                title: project.name,
                preventCreate: true,
                preventEdit: !this.data.canEditProjects,
            },
            { onClose: () => this.props.model.reload() }
        );
    }

    async openTasks(project) {
        const action = await this.orm.call("project.project", "action_view_tasks", [[project.id]]);
        this.action.doAction(action);
    }
}
