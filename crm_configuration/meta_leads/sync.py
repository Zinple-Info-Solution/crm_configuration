"""Pull Meta Lead Ads leads from the NextOra360 JSON endpoint into ERPNext Leads.

Runs every 5 minutes from the scheduler (see hooks.py) and from the
"Sync Now" button on Meta Lead Settings.

Flow: read `last_cursor` -> GET ?after=<cursor>&limit=<n> -> create one Lead per
new `lead_id` -> save `next_cursor` -> repeat until the API has nothing new.
"""

import json
from datetime import datetime, timezone

import frappe
import requests
from frappe.utils import convert_utc_to_system_timezone, now_datetime, validate_email_address
from frappe.utils import validate_phone_number

SETTINGS = "Meta Lead Settings"
MAX_PAGES_PER_RUN = 20
REQUEST_TIMEOUT = 60
TEST_LEAD_MARKER = "<test lead"


class MetaLeadAPIError(Exception):
	pass


def sync_leads(force=False):
	"""Scheduler entry point. `force` (used by the Sync Now button) runs even when disabled."""
	settings = frappe.get_single(SETTINGS)
	if not settings.enabled and not force:
		return
	run_sync(settings)


def run_sync(settings):
	api_url = (settings.api_url or "").strip()
	api_key = settings.get_password("api_key", raise_exception=False)
	if not api_url or not api_key:
		_set_status("Not configured: API URL and API Key are required.")
		return

	limit = min(max(settings.batch_limit or 100, 1), 500)
	cursor = max(settings.last_cursor or 1, 1)
	created = skipped = failed = 0

	try:
		for _page in range(MAX_PAGES_PER_RUN):
			payload = fetch_leads(api_url, api_key, cursor, limit)
			leads = payload.get("data") or []

			for lead in leads:
				result = import_lead(lead, settings)
				if result == "created":
					created += 1
				elif result == "failed":
					failed += 1
				else:
					skipped += 1

			next_cursor = payload.get("next_cursor")
			if next_cursor and int(next_cursor) > cursor:
				cursor = int(next_cursor)
				frappe.db.set_single_value(SETTINGS, "last_cursor", cursor)
			frappe.db.commit()

			if len(leads) < limit:
				break
	except Exception as e:
		frappe.db.rollback()
		frappe.log_error(title="Meta Lead Sync failed", message=frappe.get_traceback())
		_set_status(f"Error: {e}\nBefore the error: created {created}, skipped {skipped}, failed {failed}.")
		return

	_set_status(f"OK: created {created}, skipped {skipped}, failed {failed}. Cursor at {cursor}.")


def fetch_leads(api_url, api_key, after, limit):
	resp = requests.get(
		api_url,
		params={"key": api_key, "after": after, "limit": limit},
		timeout=REQUEST_TIMEOUT,
		allow_redirects=True,  # Google Apps Script answers with a redirect first
	)
	resp.raise_for_status()
	try:
		payload = resp.json()
	except ValueError:
		raise MetaLeadAPIError(f"Response is not JSON (HTTP {resp.status_code}): {resp.text[:200]}")

	if payload.get("error"):
		raise MetaLeadAPIError(f"API returned error: {payload['error']}")
	return payload


def import_lead(lead, settings):
	"""Create a Lead for one API record. Returns 'created', 'skipped' or 'failed'."""
	meta_lead_id = str(lead.get("lead_id") or "").strip()
	if not meta_lead_id:
		return "skipped"

	if settings.skip_test_leads and TEST_LEAD_MARKER in (lead.get("full_name") or ""):
		return "skipped"

	if frappe.db.exists("Lead", {"meta_lead_id": meta_lead_id}):
		return "skipped"

	frappe.db.savepoint("meta_lead")
	try:
		doc = frappe.get_doc(build_lead(lead, settings))
		doc.flags.ignore_permissions = True
		doc.insert()
		return "created"
	except frappe.DuplicateEntryError:
		frappe.db.rollback(save_point="meta_lead")
		return "skipped"
	except Exception:
		frappe.db.rollback(save_point="meta_lead")
		frappe.log_error(
			title=f"Meta Lead import failed: {meta_lead_id}",
			message=frappe.get_traceback() + "\n\nPayload:\n" + json.dumps(lead, indent=2, ensure_ascii=False),
		)
		return "failed"


def build_lead(lead, settings):
	raw_email = (lead.get("email") or "").strip()
	raw_phone = (lead.get("phone") or "").strip()
	full_name = (lead.get("full_name") or "").strip()
	company = (lead.get("company") or "").strip()

	email = validate_email_address(raw_email) if raw_email else ""
	# ERPNext rejects a second Lead with the same email: keep the raw value in the Meta fields instead.
	if email and frappe.db.exists("Lead", {"email_id": email}):
		if not frappe.db.get_single_value("CRM Settings", "allow_lead_duplication_based_on_emails"):
			email = ""

	phone = raw_phone if validate_phone_number(raw_phone) else ""

	doc = {
		"doctype": "Lead",
		"lead_name": full_name or company or raw_email or f"Meta Lead {lead.get('lead_id')}",
		"company_name": company or None,
		"email_id": email or None,
		"mobile_no": phone or None,
		"job_title": (lead.get("job_title") or "").strip() or None,
		"source": settings.lead_source or None,
		"lead_owner": settings.lead_owner or None,
		"request_type": "Product Enquiry",
		# Meta attribution
		"meta_lead_id": str(lead.get("lead_id")),
		"meta_created_time": parse_meta_time(lead.get("created_time")),
		"meta_platform": lead.get("platform"),
		"meta_is_organic": 1 if lead.get("is_organic") else 0,
		"meta_campaign_name": lead.get("campaign_name"),
		"meta_campaign_id": lead.get("campaign_id"),
		"meta_adset_name": lead.get("adset_name"),
		"meta_adset_id": lead.get("adset_id"),
		"meta_ad_name": lead.get("ad_name"),
		"meta_ad_id": lead.get("ad_id"),
		"meta_form_name": lead.get("form_name"),
		"meta_form_id": lead.get("form_id"),
		"meta_raw_email": raw_email or None,
		"meta_raw_phone": raw_phone or None,
		"meta_form_answers": format_answers(lead.get("custom_fields")),
	}
	return doc


def parse_meta_time(value):
	"""'2026-12-17T10:55:13.000Z' (UTC) -> naive datetime in the system time zone."""
	if not value:
		return None
	try:
		utc = datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
		return convert_utc_to_system_timezone(utc.replace(tzinfo=None)).replace(tzinfo=None)
	except (ValueError, TypeError):
		return None


def format_answers(custom_fields):
	"""Turn {'what_is_your_company_size_(employees)?': '1_–_25'} into readable lines."""
	if not custom_fields:
		return None
	lines = []
	for question, answer in custom_fields.items():
		q = question.replace("_", " ").strip().capitalize()
		a = str(answer if answer is not None else "").replace("_", " ").strip()
		lines.append(f"{q}\n→ {a}")
	return "\n\n".join(lines)


def _set_status(message):
	frappe.db.set_single_value(SETTINGS, {"last_synced_on": now_datetime(), "last_sync_status": message})
	frappe.db.commit()
