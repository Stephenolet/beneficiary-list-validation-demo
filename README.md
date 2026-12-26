# Beneficiary List Validation, Synthetic Demo

Before a cash transfer, the payment list has to agree with the registration list and with the list the community confirmed, and each mobile money number has to belong to the right person or carry recorded consent. This repository shows a repeatable way to run those checks and hand finance staff one decision per payment. All names, numbers and lists are fictional.

## What it checks

| Check | Output sheet |
| --- | --- |
| Records in the master list but not the community list, and the reverse; names or phones that differ between the two | Master vs community |
| One phone number registered for more than one household | Shared phones |
| Payment numbers registered to a different person | Alternative numbers |
| One action for every payment, with the reason | Payment actions, All payment checks |

Each payment gets one of four actions:

| Action | When |
| --- | --- |
| HOLD | No usable phone number, or the mobile money check found another person's name and there is no consent evidence |
| PAY WITH DOCUMENTED EXCEPTION | Another person's name on the number, with consent evidence in the verification log |
| REVIEW | The number is unknown to both lists, the master list has a different name for it, or the mobile money name differs without explanation |
| OK | Passed every check |

## How names and numbers are compared

Phone numbers are reduced to digits and written in international form. The script handles a leading zero, a lost leading zero, `.0` endings left by spreadsheets, spaces, and cells holding two numbers. Names are compared in upper case without punctuation and placed in one of these groups: exact match, same names in a different order, one name contained in the other, a likely spelling difference (Jaro-Winkler similarity at or above the threshold), or a different person. The threshold defaults to 85 and can be changed.

The country code and number length are settings. The demo uses the unassigned code 999 so that no fictional number can belong to a real subscriber.

## How to run

Python 3.9 or later:

```
pip install -r requirements.txt
python make-synthetic-lists.py
python validate-lists.py
```

For real lists, keep the column names used in `data/` and set the country code, for example `python validate-lists.py --country-code 256 --national-digits 9`. The report is written to `outputs/list-validation-report.xlsx`. A rerun gives identical results.

## Data protection

Beneficiary and payment lists hold personal data. Run the checks on a secured machine, share only the action list with the people who need it, and keep the outputs out of public repositories. `.gitignore` already excludes `data/` and `outputs/`.

## Licence and citation

Released under the MIT License. Citation details are in `CITATION.cff`.
