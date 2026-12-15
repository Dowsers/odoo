import { Component, useRef, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { useModelWithSampleData } from "@web/model/model";
import { useSetupAction } from "@web/search/action_hook";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { ActionHelper } from "@web/views/action_helper";
import { standardViewProps } from "@web/views/standard_view_props";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { SCALES } from "./gantt_renderer";

const PREFERENCES_KEY = "project_task_gantt.preferences";

export class TaskGanttController extends Component {
    static template = "project_task_gantt.Controller";
    static components = { Layout, SearchBar, CogMenu, ActionHelper };
    static props = {
        ...standardViewProps,
        Model: Function,
        Renderer: Function,
        archInfo: Object,
    };

    setup() {
        const { archInfo, resModel, fields } = this.props;
        this.dialog = useService("dialog");
        this.model = useModelWithSampleData(this.props.Model, { ...archInfo, resModel, fields });
        // Zoom level, width of the list and automatic shift: kept per browser.
        this.ui = useState({ scale: "week", leftWidth: 320, autoShift: true, ...this.readPreferences() });
        // Collapsed rows and scroll position, restored when coming back to the view.
        this.viewState = this.props.state?.viewState || { collapsed: {} };
        useSetupAction({
            rootRef: useRef("root"),
            getLocalState: () => ({ viewState: this.viewState }),
        });
        this.searchBarToggler = useSearchBarToggler();
    }

    readPreferences() {
        try {
            const preferences = JSON.parse(browser.localStorage.getItem(PREFERENCES_KEY)) || {};
            if (!(preferences.scale in SCALES)) {
                delete preferences.scale;
            }
            if (!Number.isInteger(preferences.leftWidth)) {
                delete preferences.leftWidth;
            }
            return preferences;
        } catch {
            return {};
        }
    }

    savePreferences() {
        const { scale, leftWidth, autoShift } = this.ui;
        browser.localStorage.setItem(PREFERENCES_KEY, JSON.stringify({ scale, leftWidth, autoShift }));
    }

    onCreate() {
        this.dialog.add(
            FormViewDialog,
            { resModel: this.props.resModel, title: _t("New Task"), context: this.props.context },
            { onClose: () => this.model.reload() }
        );
    }
}
