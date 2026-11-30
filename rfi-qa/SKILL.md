---
name: rfi-qa
description: Produce and QA a client RFI (Request for Information / onboarding sheet). ALWAYS run, with no exceptions, whenever an RFI is produced, created, copied from a template or another client, pre-filled, edited, sent or shared, and when the user says "make an RFI", "build the RFI", "check the RFI", "review the RFI", "QA the RFI", "RFI for [client]", "onboarding sheet", "is the RFI ready", or a client replies about their RFI. Every fact in the sheet is matched to its source (NPPES, proposal, agreement, email thread), every check runs twice through independent read paths, and an independent reviewer double-checks before anything is shared. Guarantees no other company, organization or NPI appears anywhere in the sheet (cells, dropdowns, notes, formatting rules, hidden rows, version history).
---

# RFI QA

Every RFI gets the full QA below. A copy of an RFI made for one client must never show
another client's name, entity, NPI, email or workflow. That is a confidentiality breach,
not a typo. The most common way it happens: a new RFI is made by copying an older client's
sheet, and the **dropdown option lists** (data validation), conditional-format rules and
version history still carry the old client. Those don't show up when you just read the cells.

Run this QA:
- every time you produce an RFI (see "Producing a new RFI"), before anyone else sees it,
- before an RFI is sent or shared with a client (blocking: do not share until it passes),
- every time anyone asks to check, review or update an RFI,
- whenever the client replies about the RFI or edits it,
- after every fix (re-scan until clean).

"Passes" means all three are true: both automated read paths agree and show no hard
failure (steps 2 and 3), every fact matches its source (step 4), and the independent
reviewer finds nothing you missed (step 6).

## Producing a new RFI

1. Gather the sources first: the signed agreement or proposal (products in scope, states,
   entities, go-live), the email thread (contacts, emails, what was promised, dates), call
   notes, and the client's own files (client list, payer list).
2. File → Make a copy of the clean RFI template (rule 4). Rename it `RFI- <Client>`.
3. Pre-fill only from sources. Entities and group NPIs come from NPPES (`npi_search` by
   organization name and state, then `npi_lookup` each one). Contacts come from the email
   thread. Scope comes from the agreement. Note in the comments column where each
   pre-filled value came from.
4. Reset every dropdown list (data validation) to this client: billing entities, and any
   option that names the organization ("Waiting on <Client>"). Template dropdowns are where
   other clients' names hide.
5. Write the expected-facts file (step 4 below) while the sources are open.
6. Run the full QA below. Share only after it passes.

## Hard rules

1. **No other company or organization anywhere in the sheet.** That includes cell values,
   formulas, notes, links, smart chips, dropdown option lists, conditional-format rules,
   named ranges, protected-range descriptions, filter views, tab names, hidden tabs, rows
   and columns. Payers, clearinghouses, portals and EHR vendors (Medicaid, Aetna, Availity,
   CentralReach...) are expected and allowed. Other providers, other ABA or therapy groups
   and other clients are not.
2. **No NPI that isn't the client's.** Group NPIs must be NPI-2 records whose legal name is one of the
   client's entities. Rendering-provider NPIs must be NPI-1 records whose name matches the
   person on that row. An organization NPI in an individual column, or another company's
   NPI, gets removed and the client is asked for the right one. Never fill in an NPI you
   can't tie to the person or entity without doubt.
3. **Never edit what the client typed** unless it is another company's data (rule 1 or 2).
   Flag the client's typos and gaps and ask. Fix Solum's own text, dropdowns, formulas and
   formatting directly.
4. **New RFIs start from the clean template via File → Make a copy**, never by renaming
   another client's sheet. A copy starts with no version history; a renamed sheet keeps the
   old client's history, and anyone with edit access can open it.
5. **No client data in this repo.** This skill is public. Client names, NPIs, Tax IDs and
   findings stay in the conversation and in the client's sheet.

## Step 1: Find the sheet and its context

- Drive: `search_files` with `title contains 'RFI'` plus the client name. Note the owner,
  who it's shared with, and the last modified time.
- Gmail: search the client's domain for the welcome / RFI thread and **read the whole thread**
  (`get_thread`; search previews only show the oldest messages). Client replies often report
  problems, including screenshots (download and look at them).
- The proposal or deck for the client, if it exists, to know which products, entities and
  states are in scope.

## Step 2: Pull the whole sheet, twice, through two independent read paths

Don't trust the Drive text preview. It shows sample rows only and no dropdowns.
Call Google Sheets `get_spreadsheet` with `includeGridData: true` and this field mask:

```
properties.title, namedRanges, developerMetadata, sheets.properties, sheets.protectedRanges,
sheets.filterViews, sheets.basicFilter, sheets.conditionalFormats, sheets.developerMetadata,
sheets.data.startRow, sheets.data.startColumn, sheets.data.rowMetadata.hiddenByUser,
sheets.data.columnMetadata.hiddenByUser, sheets.data.rowData.values.userEnteredValue,
sheets.data.rowData.values.formattedValue, sheets.data.rowData.values.note,
sheets.data.rowData.values.hyperlink, sheets.data.rowData.values.dataValidation,
sheets.data.rowData.values.chipRuns, sheets.data.rowData.values.textFormatRuns.format.link
```

The result is usually too large to return inline and gets saved to a file. That file is the input for step 3.

Then pull the second read path at the same time: Drive `download_file_content` with
`exportMimeType: application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`. The
export is a different serializer. It contains every string, number, dropdown definition,
comment and defined name in the workbook, so anything the API read missed shows up as a
mismatch. Pull both within minutes of each other, because the client may be editing.

## Step 3: Run the scanner

```
python3 -I <skill dir>/scripts/scan_rfi.py <saved.json> \
  --client "<Client short name>" --client "<Legal entity name>" --domain <clientdomain.com> \
  --xlsx <export.xlsx> --expect <scratchpad>/expect_<client>.json
```

Add `--allow "<payer or vendor>"` for any legitimate payer or vendor the scanner doesn't know.
Exit code 1 means a hard failure: foreign organization, foreign email domain, an NPI that fails
its check digit, a mismatch between the two read paths, or an NPI or legal entity that is not
in the expected-facts file. Read every flag:

| Flag | What to do |
|---|---|
| FOREIGN_ORG | Remove it now (rule 1). For dropdowns, replace the option list with the client's own entities. |
| FOREIGN_DOMAIN | An email at another company: remove it, or confirm with the user if it's a legitimate vendor. |
| SOURCE_MISMATCH | The API read and the export disagree. Re-pull both. If it persists, open the sheet and find out which one is right before going on. |
| UNEXPECTED | An NPI or legal entity in the sheet that no source supports. Treat it as foreign until a source proves otherwise. |
| MISSING | A fact the sources say should be there is absent or written differently. Fix it if it's Solum's text; ask the client if it's theirs. |
| DOMAIN_TYPO | Client typo in its own domain: flag it to the client (invoices and alerts would bounce). |
| NPI | Verify each one in NPPES (step 5). |
| BAD_NPI | Not a valid NPI: ask the client. |
| HIDDEN | Look at it. Hidden content is still shared with the client. |
| STATUS_MISMATCH | Completed with no answer → confirm or set back to Pending. Pending with an answer → review and update. |
| HARDCODED_COUNT | Replace with a formula: `=COUNTIF(B6:B27,"Completed")&" of "&COUNTA(B6:B27)&" completed"` (adjust the range). |
| PLACEHOLDER | Template text left in a data cell: fill it in or ask. |
| HEADERLESS_DV | Dropdown with no header: add the header (for example "PA required?") or remove the dropdown. |
| EMPTY_TAB | Fill it with the open items or hide it. |
| DATE_COERCED | Sheets stored the client's answer as a date. Set the cell to plain text and restore what they meant (ask if unsure). |

The scanner is a floor, not a ceiling. Its organization detection is a heuristic, so also
read every dropdown list and every non-client proper noun yourself.

## Step 4: Match every fact to its source

Build `expect_<client>.json` in the scratchpad (never in this repo) from the sources,
not from the sheet:

```json
{"npis": {"<NPI>": "<legal name or person, as NPPES has it>"},
 "entities": ["<LEGAL NAME LLC>"],
 "emails": ["<person@clientdomain.com>"],
 "payers": ["<Payer>"],
 "facts": ["<exact text that must appear, e.g. BAA date, address, contact name>"]}
```

The scanner prints a MATCH / MISSING / UNEXPECTED line for each item. Also check by hand
what can't be matched as exact text:

| What | Source of truth |
|---|---|
| Entity legal names, group NPIs, addresses | NPPES (step 5) |
| Rendering providers' names and NPIs | NPPES, and the client's own provider list |
| States served | Agreement or proposal, and the NPPES addresses |
| Products in scope (eligibility, coverage monitoring, prior auth...) | Signed agreement or proposal |
| Contacts, roles and emails | Email thread signatures and the client's own answers |
| BAA date, client list date, client count | The email or file where it happened |
| Payers and portals | The client's payer list and answers; every payer named anywhere is on the payers tab |
| Promises in Solum's comments ("already ran", "being set up") | What was actually done. Don't leave a claim you can't back up. |
| Deadlines (payer rule changes, go-live) | The payer notice, the agreement |

Every row must read MATCH. A value with no source gets one, gets asked about, or comes out.

## Step 5: Verify every NPI in NPPES

For each NPI the scanner lists, run `npi_lookup` and check:
- **Type** matches the column: Group NPI → NPI-2; Individual / Rendering NPI → NPI-1.
- **Name** matches the row: the client's legal entity, or that exact person.
- **Status** is active (A).
- **Taxonomy** fits the service (for ABA: 103K00000X Behavior Analyst, 106E00000X Assistant
  Behavior Analyst, 106S00000X Behavior Technician).
- **License state** covers the state where they'll render services. Flag providers with no
  license on file for that state, and records not updated in years.
- **Sole proprietor = YES** on a rendering provider: confirm they bill under the client's
  group, not their own NPI.
- If an NPI belongs to someone else or to an organization, remove it (rule 2). Use
  `npi_search` by name to find candidates, but only fill one in if it's unambiguous;
  otherwise ask the client.

## Step 6: Read the content end to end, then get an independent second review

Go row by row on every tab:
- Every question has a sensible answer, or is honestly Pending.
- Answers that conflict with each other or with the proposal (states, entities, payers,
  CPT codes, places of service, EHR).
- Payers mentioned in any answer also appear on the payers tab, with a portal and an
  access status.
- Every rendering provider has a billing entity, a state and their credentialed payers.
- Names and emails spelled the same way everywhere (and the same as in the email thread).
- Solum's own instructions and comments: no typos, no stale promises, no wrong names.
- Dates and deadlines (payer rule changes, go-live) and whether the open items block them.
- Nothing that shouldn't be in a sheet: passwords, PHI or patient documents.
- Solum's own comments are current: nothing still promising an event that already happened
  ("on the kickoff call" after the kickoff) or a step already done ("being set up").
- What Solum has told the client since (emails like "your account is ready", portal names,
  setup decisions) is reflected in the sheet, and the sheet doesn't contradict it.
- Deadlines from the sources (payer rule changes, go-live) are in the sheet, next to the
  items that block them.
- NPPES credentials match the role: a row listed as a BCBA should show a BCBA credential and a
  license in the state served. Flag a missing credential, another state's license, or a
  sole-proprietor NPI.
- Values no source supports (Tax IDs, names spelled differently across sources) are marked
  unverified and asked about, not assumed.
- Client-facing documents that go with the RFI (the proposal, welcome email) name no other
  client unless the user has approved them as references.

Then double-check with an independent reviewer: a fresh subagent that gets only the sheet ID,
the client's name and domain, and where the sources are. Don't give it your findings or your
expected-facts file. It runs steps 2 to 5 on its own, including its own NPPES lookups, and
returns its own contamination verdict, NPI table and mismatch list. Compare its results with
yours. Any difference gets resolved against the primary source before you report. Re-run it
after fixes when the first round found anything.

## Step 7: Fix, re-scan, report

1. Fix Solum-side issues and remove anything foreign (rules 1 to 3) in one batch through
   `update_spreadsheet` (`setDataValidation`, `updateCells`). Write each cell with its own
   `updateCells` and an exact `range` covering only that cell or a run of cells you are
   setting. Never pad a row with empty `{}` cells to reach a later column: with
   `fields: "userEnteredValue"` an empty cell is written as blank and erases what was there.
2. Prove the edit touched only what you meant. Diff the sheet before and after (both
   `get_spreadsheet` pulls, cell by cell). Every changed cell must be one you intended; any
   cell that went from a value to blank, or changed when you didn't mean it to, is restored
   from the earlier pull before you do anything else, and the user is told.
3. Pull the sheet again through both read paths (step 2) and re-run the scanner with
   `--xlsx` and `--expect`. Repeat until there are no hard failures and no MISSING item
   that is Solum's to fix.
4. If foreign data was ever in a sheet the client can edit, tell the user it is still in
   version history and offer a fresh copy (rule 4) to replace the shared one.
5. Report to the user in this order:
   - **Contamination check:** PASS or FAIL, with exactly what was found and removed.
   - **Double check:** what each read path saw (counts of NPIs, entities, dropdown options),
     whether they agree, and whether the independent reviewer agrees.
   - **Match table:** every fact, its value in the sheet, its source, and MATCH or the mismatch.
   - **NPI table:** every NPI with type, name match, status and license notes.
   - **Fixed by Solum:** each change, and the before/after diff result.
   - **Status check:** every row's status against what Solum has actually done (setup
     emails, Slack, the platform). Completed only with evidence; otherwise In Progress or
     Pending Information, with a comment that says what is still needed.
   - **Needs the client:** each item, with the cell and the question to ask.
   - **Timing risks:** deadlines and blockers.
   - Link to the sheet.
6. Offer to draft the client reply as a Gmail draft. Never send it without the user's OK.
