# Copyright (c) 2026, akshay and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class MetaLeadSettings(Document):
	def validate(self):
		if self.batch_limit and not 1 <= self.batch_limit <= 500:
			frappe.throw("Batch Limit must be between 1 and 500.")
		if self.last_cursor is not None and self.last_cursor < 1:
			self.last_cursor = 1


@frappe.whitelist()
def sync_now():
	frappe.only_for(("System Manager", "Sales Manager"))
	frappe.enqueue(
		"crm_configuration.meta_leads.sync.sync_leads",
		queue="long",
		job_id="meta_lead_sync",
		deduplicate=True,
		force=True,  # sync_leads(force=True): run even if "Enabled" is off
	)
	return "queued"
