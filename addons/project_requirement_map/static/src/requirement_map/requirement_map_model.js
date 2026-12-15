import { KeepLast } from "@web/core/utils/concurrency";
import { Model } from "@web/model/model";

export class RequirementMapModel extends Model {
    setup(params) {
        this.meta = params;
        this.keepLast = new KeepLast();
        this.searchParams = null;
        this.data = null;
        this.stamp = 0;
    }

    async load(searchParams) {
        this.searchParams = searchParams;
        await this.fetch();
    }

    async reload() {
        await this.fetch();
        this.notify();
    }

    hasData() {
        return Boolean(this.data && this.data.projects.length);
    }

    async fetch() {
        const { resModel, limit } = this.meta;
        const { domain, context } = this.searchParams;
        const relational = { fields: { display_name: {} } };
        const result = await this.keepLast.add(
            this.orm.webSearchRead(resModel, domain, {
                specification: {
                    name: {},
                    department_id: relational,
                    user_id: relational,
                    open_task_count: {},
                    task_count: {},
                },
                limit,
                context,
            })
        );
        const projects = result.records.map((record) => ({
            id: record.id,
            name: record.name,
            departmentId: record.department_id ? record.department_id.id : false,
            departmentName: record.department_id ? record.department_id.display_name : "",
            manager: record.user_id ? record.user_id.display_name : "",
            openTasks: record.open_task_count,
            tasks: record.task_count,
        }));
        const extra = await this.keepLast.add(
            this.orm.call(resModel, "requirement_map_get_data", [projects.map((project) => project.id)], {
                context,
            })
        );
        this.data = {
            // Changes with every reading: tells the renderer to place the bubbles again.
            stamp: ++this.stamp,
            projects,
            projectById: new Map(projects.map((project) => [project.id, project])),
            departments: extra.departments,
            requirements: extra.requirements.map((values) => ({
                id: values.id,
                name: values.name,
                state: values.state,
                sourceId: values.project_id,
                targetId: values.target_project_id,
                taskCount: values.task_count,
                closedTaskCount: values.closed_task_count,
            })),
            // Where an administrator has put the teams: { team key: [x, y] }, empty if nobody did.
            layout: extra.layout || {},
            canEditRequirements: extra.can_edit_requirements,
            canEditProjects: extra.can_edit_projects,
            canEditLayout: Boolean(extra.can_edit_layout),
            count: result.length,
            truncated: result.length > projects.length,
        };
    }

    /**
     * Saves where the teams are on the map, for every user.
     *
     * @param {Object|false} positions `{ team key: [x, y] }`, or false to let
     *      the map place the teams by itself again
     */
    async saveLayout(positions) {
        await this.orm.call(this.meta.resModel, "requirement_map_save_layout", [positions]);
        await this.reload();
    }

    /** Moves a project to a team (`false`: no team). */
    async setDepartment(projectId, departmentId) {
        await this.orm.write(this.meta.resModel, [projectId], { department_id: departmentId || false });
        await this.reload();
    }
}
