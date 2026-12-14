"""Drop the retired ``RAI *`` DocTypes (and their data) after the move to ``Commerce *``.

NOT registered in patches.txt. It deletes data, so it runs only after the owner's OK, by hand:

    bench --site <site> execute rai_commerce_agent.patches.drop_old_rai_doctypes.preview   # counts only
    bench --site <site> execute rai_commerce_agent.patches.drop_old_rai_doctypes.run       # deletes

The shop data was demo data; stores re-sync from the shop and keys are entered again on the Integrations page.
"""

import frappe

OLD_DOCTYPES = (
    "RAI Agent Action",
    "RAI Agent Policy",
    "RAI Agent Run",
    "RAI Channel Connection",
    "RAI Conversation",
    "RAI Courier Connection",
    "RAI Customer Profile",
    "RAI Message",
    "RAI Order Snapshot",
    "RAI Parcel",
    "RAI Platform Settings",
    "RAI Store Connection",
    "RAI Sync Log",
    "RAI Tenant Settings",
)


def preview() -> dict:
    """Row counts of what ``run`` would delete. Changes nothing."""
    out = {}
    for name in OLD_DOCTYPES:
        if frappe.db.exists("DocType", name):
            single = frappe.db.get_value("DocType", name, "issingle")
            out[name] = "single" if single else frappe.db.count(name)
    return out


def run() -> list[str]:
    dropped = []
    for name in OLD_DOCTYPES:
        if frappe.db.exists("DocType", name):
            frappe.delete_doc("DocType", name, force=True, ignore_permissions=True, delete_permanently=True)
            dropped.append(name)
    frappe.db.commit()
    return dropped
