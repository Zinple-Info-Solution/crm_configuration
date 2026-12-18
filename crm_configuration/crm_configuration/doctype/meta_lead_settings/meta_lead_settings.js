// Copyright (c) 2026, akshay and contributors
// For license information, please see license.txt

frappe.ui.form.on("Meta Lead Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Sync Now"), () => {
			frappe
				.call("crm_configuration.crm_configuration.doctype.meta_lead_settings.meta_lead_settings.sync_now")
				.then(() => frappe.show_alert({ message: __("Sync started in the background"), indicator: "green" }));
		});
	},
});
