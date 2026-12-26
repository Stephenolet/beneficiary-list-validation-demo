"""Write four fictional beneficiary lists to data/ for the validation demo.

master-list.csv          registration list agreed before payment
community-list.csv       list confirmed by community verification
payment-list.csv         list prepared for mobile money payment
mm-verification-log.csv  result of checking the name each payment number is registered to

Names are made up from random syllables. Phone numbers use the unassigned country
code 999, so none can belong to a real subscriber. Known problems are planted so the
checks have something to find.
"""

import csv
import os
import random

rng = random.Random(23)
SYL = ["ka", "lo", "mi", "na", "be", "ri", "to", "sa", "du", "ne", "ra", "go", "li", "ma", "te", "ju", "ko", "ba", "zi", "pe"]


def word(n=None):
    return "".join(rng.choice(SYL) for _ in range(n or rng.choice([2, 3]))).capitalize()


def person():
    return f"{word()} {word()}" if rng.random() < 0.8 else f"{word()} {word()} {word(2)}"


def phone():
    return "7" + "".join(rng.choice("0123456789") for _ in range(8))


def messy(national):
    """Write a number the way it tends to arrive in spreadsheets."""
    style = rng.random()
    if style < 0.45:
        return "0" + national
    if style < 0.65:
        return national + ".0"
    if style < 0.8:
        return "+999 " + national
    if style < 0.9:
        return "0" + national[:3] + " " + national[3:6] + " " + national[6:]
    return "0" + national + " / 0" + phone()


def typo(name):
    parts = name.split()
    i = rng.randrange(len(parts))
    w = parts[i]
    j = rng.randrange(1, len(w))
    parts[i] = w[:j] + w[j + 1:] if len(w) > 4 else w + "a"
    return " ".join(parts)


def write(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    os.makedirs("data", exist_ok=True)
    sites = ["Site A", "Site B", "Site C", "Site D"]
    master = []
    for i in range(1, 241):
        master.append({"group_id": f"RG-{i:04d}", "household_head": person(), "phone": phone(),
                       "site": rng.choice(sites), "zone": f"Zone {rng.randint(1, 6)}",
                       "household_size": rng.randint(1, 11)})
    # Two households registered with the same phone number.
    for a, b in [(12, 87), (140, 141)]:
        master[b]["phone"] = master[a]["phone"]

    community = []
    for m in master:
        r = rng.random()
        if r < 0.03:
            continue  # not confirmed by the community
        row = {"group_id": m["group_id"].replace("-", "_") if rng.random() < 0.2 else m["group_id"],
               "household_head": m["household_head"], "phone": messy(m["phone"]), "site": m["site"]}
        if r < 0.08:
            row["household_head"] = typo(m["household_head"])
        elif r < 0.12:
            row["household_head"] = " ".join(reversed(m["household_head"].split()))
        elif r < 0.15:
            row["phone"] = messy(phone())
        elif r < 0.17:
            row["household_head"] = person()
        community.append(row)
    for i in range(241, 245):  # confirmed by the community but missing from the master list
        community.append({"group_id": f"RG-{i:04d}", "household_head": person(), "phone": messy(phone()),
                          "site": rng.choice(sites)})

    payment, log = [], []
    for m in master[:220]:
        mm_name = m["household_head"]
        num = m["phone"]
        r = rng.random()
        if r < 0.08:
            mm_name = person()  # number registered to someone else, for example a relative
        elif r < 0.12:
            mm_name = " ".join(reversed(m["household_head"].split()))
        elif r < 0.15:
            mm_name = typo(m["household_head"])
        shown = messy(num)
        if rng.random() < 0.02:
            shown = "no phone"
        elif rng.random() < 0.02:
            shown = "07" + num[:5]  # too short
        payment.append({"payment_ref": f"PAY-{len(payment) + 1:04d}", "participant_name": m["household_head"],
                        "mm_registered_name": mm_name, "phone": shown, "site": m["site"],
                        "amount": rng.choice([150, 180, 210])})
        mismatch = mm_name != m["household_head"] and sorted(mm_name.split()) != sorted(m["household_head"].split())
        log.append({"phone": "0" + num, "verified_name": mm_name,
                    "result": "Mismatch" if mismatch and r < 0.08 else "Match",
                    "consent_form": "Yes" if (r < 0.08 and rng.random() < 0.5) else "",
                    "comment": "Relative's number, written consent seen" if (r < 0.04) else ""})
    for i in range(3):  # numbers on the payment list that no list knows
        payment.append({"payment_ref": f"PAY-{len(payment) + 1:04d}", "participant_name": person(),
                        "mm_registered_name": person(), "phone": messy(phone()), "site": rng.choice(sites),
                        "amount": 180})

    write("data/master-list.csv", master)
    write("data/community-list.csv", community)
    write("data/payment-list.csv", payment)
    write("data/mm-verification-log.csv", log)
    print(f"Wrote data/: master {len(master)}, community {len(community)}, payment {len(payment)}, log {len(log)}")


if __name__ == "__main__":
    main()
