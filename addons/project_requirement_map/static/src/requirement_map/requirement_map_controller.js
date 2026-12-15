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

const PREFERENCES_KEY = "project_requirement_map.preferences";
export const LEVELS = ["projects", "teams"];
export const SIZES = ["open", "all"];

export class RequirementMapController extends Component {
    static template = "project_requirement_map.Controller";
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
        // Level, size of the bubbles and satisfied requirements: kept per browser.
        this.ui = useState({ level: "projects", size: "open", showDone: false, ...this.readPreferences() });
        // Zoom, position and selection, restored when coming back to the view.
        this.viewState = this.props.state?.viewState || {};
        useSetupAction({
            rootRef: useRef("root"),
            getLocalState: () => ({ viewState: this.viewState }),
        });
        this.searchBarToggler = useSearchBarToggler();
    }

    readPreferences() {
        try {
            const preferences = JSON.parse(browser.localStorage.getItem(PREFERENCES_KEY)) || {};
            if (!LEVELS.includes(preferences.level)) {
                delete preferences.level;
            }
            if (!SIZES.includes(preferences.size)) {
                delete preferences.size;
            }
            if (typeof preferences.showDone !== "boolean") {
                delete preferences.showDone;
            }
            return preferences;
        } catch {
            return {};
        }
    }

    savePreferences() {
        const { level, size, showDone } = this.ui;
        browser.localStorage.setItem(PREFERENCES_KEY, JSON.stringify({ level, size, showDone }));
    }

    get canCreate() {
        return Boolean(this.model.data?.canEditRequirements);
    }

    onCreate() {
        this.dialog.add(
            FormViewDialog,
            { resModel: "project.requirement", title: _t("New Requirement") },
            { onClose: () => this.model.reload() }
        );
    }
}
