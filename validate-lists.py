"""Check a payment list against the registration and community lists before a cash transfer.

Usage:
    python validate-lists.py                      # reads data/, writes outputs/
    python validate-lists.py --country-code 256 --national-digits 9 --threshold 85

Every row of the payment list gets one action (HOLD, PAY WITH DOCUMENTED EXCEPTION,
REVIEW or OK) and the reason for it. The workbook also lists records that differ between
the master and community lists, phone numbers shared by more than one household, and
payment numbers registered to someone other than the participant.
"""

import argparse
import os
import re

import pandas as pd
from openpyxl.styles import Font

from listcheck.matching import name_category, name_score, norm_phone

ACTION_ORDER = {"HOLD": 0, "PAY WITH DOCUMENTED EXCEPTION": 1, "REVIEW": 2, "OK": 3}


def norm_group(value) -> str:
    text = "" if pd.isna(value) else str(value).upper().replace("_", "-")
    return re.sub(r"[^A-Z0-9-]", "", text)


def joined(values) -> str:
    return "; ".join(sorted({str(v) for v in values if str(v)}))


def load(folder, args):
    def read(name):
        return pd.read_csv(os.path.join(folder, name), dtype=str).fillna("")

    master, community = read("master-list.csv"), read("community-list.csv")
    payment, log = read("payment-list.csv"), read("mm-verification-log.csv")
    for df in (master, community, payment, log):
        df["phone_norm"] = df["phone"].map(lambda p: norm_phone(p, args.country_code, args.national_digits))
    for df in (master, community):
        df["group_norm"] = df["group_id"].map(norm_group)
    return master, community, payment, log


def compare_master_community(master, community, threshold):
    m = master[["group_norm", "household_head", "phone_norm", "site"]]
    c = community[["group_norm", "household_head", "phone_norm"]]
    both = m.merge(c, on="group_norm", how="outer", suffixes=("_master", "_community"), indicator=True)
    rows = []
    for _, r in both.iterrows():
        if r["_merge"] == "left_only":
            issue, category = "In master list only", ""
        elif r["_merge"] == "right_only":
            issue, category = "In community list only", ""
        else:
            category = name_category(r["household_head_master"], r["household_head_community"], threshold)
            name_ok = category != "Different person"
            phone_ok = r["phone_norm_master"] == r["phone_norm_community"]
            if name_ok and phone_ok:
                continue
            issue = ("Name and phone differ" if not name_ok and not phone_ok
                     else "Different name" if not name_ok else "Different phone")
        rows.append({"group_id": r["group_norm"], "issue": issue, "name_comparison": category,
                     "name_master": r.get("household_head_master", ""), "name_community": r.get("household_head_community", ""),
                     "phone_master": r.get("phone_norm_master", ""), "phone_community": r.get("phone_norm_community", ""),
                     "site": r.get("site", "")})
    return pd.DataFrame(rows).fillna("")


def shared_phones(master):
    g = master[master["phone_norm"] != ""].groupby("phone_norm")
    out = g.agg(households=("group_norm", "count"), group_ids=("group_norm", joined),
                names=("household_head", joined)).reset_index()
    return out[out["households"] > 1].rename(columns={"phone_norm": "phone"})


def check_payments(payment, master, community, log, threshold):
    m_by_phone = master[master["phone_norm"] != ""].groupby("phone_norm")["household_head"].apply(list).to_dict()
    c_phones = set(community["phone_norm"]) - {""}
    last_log = log[log["phone_norm"] != ""].groupby("phone_norm").tail(1).set_index("phone_norm")
    rows = []
    for _, p in payment.iterrows():
        ph = p["phone_norm"]
        master_names = m_by_phone.get(ph, [])
        best = max((name_score(p["participant_name"], n) for n in master_names), default=float("nan"))
        mm_cat = name_category(p["participant_name"], p["mm_registered_name"], threshold)
        entry = last_log.loc[ph] if ph in last_log.index else None
        mismatch = entry is not None and entry["result"].strip().lower() == "mismatch"
        consent = entry is not None and (entry["consent_form"].strip().lower() == "yes" or "consent" in entry["comment"].lower())

        if not ph:
            action, reason = "HOLD", "Payment phone missing or not a valid number"
        elif mismatch and not consent:
            action, reason = "HOLD", "Number registered to another name, no consent evidence"
        elif mismatch and consent:
            action, reason = "PAY WITH DOCUMENTED EXCEPTION", "Number registered to another name, consent evidence on file"
        elif not master_names and ph not in c_phones:
            action, reason = "REVIEW", "Payment phone not found in master or community list"
        elif master_names and best < threshold:
            action, reason = "REVIEW", "Master list has a different name for this phone"
        elif mm_cat == "Different person":
            action, reason = "REVIEW", "Mobile money name differs from participant and the log does not explain it"
        else:
            action, reason = "OK", "Passed all checks"
        rows.append({"payment_ref": p["payment_ref"], "action": action, "reason": reason,
                     "participant_name": p["participant_name"], "mm_registered_name": p["mm_registered_name"],
                     "mm_name_comparison": mm_cat, "phone_as_given": p["phone"], "phone_checked": ph,
                     "master_names_for_phone": joined(master_names),
                     "best_score_vs_master": "" if pd.isna(best) else best,
                     "log_result": "" if entry is None else entry["result"],
                     "consent_evidence": "Yes" if consent else "", "site": p["site"], "amount": p["amount"]})
    out = pd.DataFrame(rows)
    out["_o"] = out["action"].map(ACTION_ORDER)
    return out.sort_values(["_o", "payment_ref"]).drop(columns="_o")


METHOD = [
    ("Phone numbers", "Digits only; a leading 0 or a missing leading 0 is converted to the country code; '.0' "
                      "endings from spreadsheets are removed; when a cell holds several numbers the first valid one is used."),
    ("Group IDs", "Upper case, underscores read as hyphens, other symbols dropped."),
    ("Name comparison", "Upper case without punctuation. Exact match; same names in a different order; one name contained "
                        "in the other; or Jaro-Winkler similarity on the raw and the sorted names, whichever is higher."),
    ("Threshold", "A similarity at or above the threshold counts as the same person. Set with --threshold."),
    ("HOLD", "No usable phone, or the mobile money check found another person's name and no consent evidence."),
    ("PAY WITH DOCUMENTED EXCEPTION", "Another person's name on the number, with consent evidence in the log."),
    ("REVIEW", "Phone unknown to both lists, a different name in the master list for the phone, or an unexplained "
               "difference between the participant and the mobile money name."),
    ("Limits", "The checks rely on what the lists record. They do not replace contact with the household."),
]


def write_workbook(path, sheets):
    with pd.ExcelWriter(path, engine="openpyxl") as w:
        for name, df in sheets.items():
            df.to_excel(w, sheet_name=name, index=False)
            ws = w.sheets[name]
            ws.freeze_panes = "A2"
            for cell in ws[1]:
                cell.font = Font(bold=True)
            for col in ws.columns:
                width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width + 2), 60)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="outputs")
    ap.add_argument("--country-code", default="999")
    ap.add_argument("--national-digits", type=int, default=9)
    ap.add_argument("--threshold", type=float, default=85)
    args = ap.parse_args()

    master, community, payment, log = load(args.data, args)
    mvc = compare_master_community(master, community, args.threshold)
    dup = shared_phones(master)
    pay = check_payments(payment, master, community, log, args.threshold)
    alt = pay[pay["mm_name_comparison"] == "Different person"]

    counts = pay["action"].value_counts()
    summary = pd.DataFrame({"measure": [
        "Master list records", "Community list records", "Payment list records",
        "Payments OK", "Payments needing review", "Payments with documented exception", "Payments on hold",
        "Master and community differences", "Phones shared by more than one household",
        "Payment numbers registered to a different person"],
        "value": [len(master), len(community), len(payment),
                  counts.get("OK", 0), counts.get("REVIEW", 0), counts.get("PAY WITH DOCUMENTED EXCEPTION", 0),
                  counts.get("HOLD", 0), len(mvc), len(dup), len(alt)]})

    os.makedirs(args.out, exist_ok=True)
    write_workbook(os.path.join(args.out, "list-validation-report.xlsx"), {
        "Summary": summary,
        "Payment actions": pay[pay["action"] != "OK"],
        "All payment checks": pay,
        "Master vs community": mvc,
        "Shared phones": dup,
        "Alternative numbers": alt,
        "Method": pd.DataFrame(METHOD, columns=["item", "rule"]),
    })
    pay.to_csv(os.path.join(args.out, "payment-checks.csv"), index=False)
    print(summary.to_string(index=False))
    print(f"Report written to {args.out}/list-validation-report.xlsx")


if __name__ == "__main__":
    main()
