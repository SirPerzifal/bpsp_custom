/** @odoo-module **/

import { floatField } from "@web/views/fields/float/float_field";
import { formatFloat } from "@web/views/fields/formatters";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { session } from "@web/session";
import { MrpShouldConsumeOwl } from "@mrp/widgets/mrp_should_consume";

const originalExtractProps = floatField.extractProps;

function applyHideTrailingZeros(params, props) {
    // Company setting from session_info. Monetary widget is separate and keeps decimals.
    if (session.bpsp_hide_qty_trailing_zeros) {
        const explicit = params.options && "hide_trailing_zeros" in params.options;
        if (!explicit || params.options.hide_trailing_zeros) {
            props.trailingZeros = false;
        }
    }
    return props;
}

floatField.extractProps = (params) => {
    const props = originalExtractProps(params);
    return applyHideTrailingZeros(params, props);
};

const mrpField = registry.category("fields").get("mrp_should_consume", null);
if (mrpField) {
    const origMrpExtractProps = mrpField.extractProps;
    mrpField.extractProps = (params) => {
        const props = origMrpExtractProps(params);
        return applyHideTrailingZeros(params, props);
    };
}

patch(MrpShouldConsumeOwl.prototype, {
    get shouldConsumeQty() {
        const options = {
            ...this.fields.should_consume_qty,
            ...this.nodeOptions,
        };
        if (session.bpsp_hide_qty_trailing_zeros) {
            options.trailingZeros = false;
        }
        return formatFloat(this.record.data.should_consume_qty, options);
    },
});
