import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def after_install():
	setup()


def after_migrate():
	setup()


def setup():
	create_lead_source()
	create_custom_fields(get_lead_custom_fields(), update=True)
	set_default_lead_source()


def create_lead_source():
	if not frappe.db.exists("Lead Source", "Meta Ads"):
		frappe.get_doc({"doctype": "Lead Source", "source_name": "Meta Ads"}).insert(ignore_permissions=True)


def set_default_lead_source():
	# Done here, not as a field default: Frappe saves Single doctypes during install,
	# before the "Meta Ads" Lead Source exists, and a link default would fail validation.
	if not frappe.db.get_single_value("Meta Lead Settings", "lead_source"):
		frappe.db.set_single_value("Meta Lead Settings", "lead_source", "Meta Ads")


def get_lead_custom_fields():
	ro = {"read_only": 1}
	return {
		"Lead": [
			{
				"fieldname": "meta_section",
				"label": "Meta Lead Ads",
				"fieldtype": "Section Break",
				"collapsible": 1,
				"insert_after": "notes",
			},
			{"fieldname": "meta_lead_id", "label": "Meta Lead ID", "fieldtype": "Data", "unique": 1,
			 "in_standard_filter": 1, "insert_after": "meta_section", **ro},
			{"fieldname": "meta_created_time", "label": "Submitted On (Meta)", "fieldtype": "Datetime",
			 "insert_after": "meta_lead_id", **ro},
			{"fieldname": "meta_platform", "label": "Platform", "fieldtype": "Data",
			 "description": "fb = Facebook, ig = Instagram", "insert_after": "meta_created_time", **ro},
			{"fieldname": "meta_is_organic", "label": "Organic", "fieldtype": "Check",
			 "insert_after": "meta_platform", **ro},
			{"fieldname": "meta_campaign_name", "label": "Campaign", "fieldtype": "Data",
			 "in_standard_filter": 1, "insert_after": "meta_is_organic", **ro},
			{"fieldname": "meta_adset_name", "label": "Ad Set", "fieldtype": "Data",
			 "insert_after": "meta_campaign_name", **ro},
			{"fieldname": "meta_ad_name", "label": "Ad", "fieldtype": "Data",
			 "insert_after": "meta_adset_name", **ro},
			{"fieldname": "meta_form_name", "label": "Form", "fieldtype": "Data",
			 "insert_after": "meta_ad_name", **ro},
			{"fieldname": "meta_column_break", "fieldtype": "Column Break", "insert_after": "meta_form_name"},
			{"fieldname": "meta_raw_email", "label": "Email (as submitted)", "fieldtype": "Data",
			 "insert_after": "meta_column_break", **ro},
			{"fieldname": "meta_raw_phone", "label": "Phone (as submitted)", "fieldtype": "Data",
			 "insert_after": "meta_raw_email", **ro},
			{"fieldname": "meta_campaign_id", "label": "Campaign ID", "fieldtype": "Data",
			 "insert_after": "meta_raw_phone", **ro},
			{"fieldname": "meta_adset_id", "label": "Ad Set ID", "fieldtype": "Data",
			 "insert_after": "meta_campaign_id", **ro},
			{"fieldname": "meta_ad_id", "label": "Ad ID", "fieldtype": "Data",
			 "insert_after": "meta_adset_id", **ro},
			{"fieldname": "meta_form_id", "label": "Form ID", "fieldtype": "Data",
			 "insert_after": "meta_ad_id", **ro},
			{"fieldname": "meta_answers_section", "fieldtype": "Section Break", "insert_after": "meta_form_id"},
			{"fieldname": "meta_form_answers", "label": "Form Answers", "fieldtype": "Small Text",
			 "insert_after": "meta_answers_section", **ro},
		]
	}
