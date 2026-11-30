#!/usr/bin/env python3
"""Deterministic QA scan of a client RFI Google Sheet.

Input: the JSON saved from the Google Sheets `get_spreadsheet` call described in
SKILL.md (includeGridData=true plus the field mask listed there).

It reads every place a value can hide in a sheet (cells, formulas, notes, links,
smart chips, dropdown option lists, conditional-format rules, named ranges,
protected ranges, filter views, hidden rows, columns and tabs) and flags:

  FOREIGN_ORG      text naming a company that is not the client, a payer or a known vendor.
                   Any hit in a dropdown option list, note or hidden place is a hard failure.
  FOREIGN_DOMAIN   an email domain that is neither the client's nor Solum's
  DOMAIN_TYPO      an email domain a character or two away from the client's domain
  NPI              every 10-digit number that passes the NPI check digit, with the NPI
                   type its column implies (Group -> NPI-2, Individual -> NPI-1).
                   Each one still has to be looked up in NPPES (see SKILL.md).
  BAD_NPI          a 10-digit number in an NPI column that fails the check digit
  PLACEHOLDER      template text left in a data or answer cell ("please add the rest", "TBD")
  STATUS_MISMATCH  Completed with an empty answer, or Pending with an answer
  HARDCODED_COUNT  a progress counter typed as text instead of a formula
  HEADERLESS_DV    a dropdown column with no header
  EMPTY_TAB        a tab with headers and no data rows
  HIDDEN           hidden tabs, rows or columns (shared with the client even if hidden)
  DATE_COERCED     an answer like "5-8" that Sheets silently stored as a date

Double check (--xlsx): the same sheet exported from Drive as .xlsx is a second, independent
read path. Every string, number, dropdown list, comment and defined name in the export is
checked the same way, and the two reads are compared:
  SOURCE_MISMATCH  NPIs, emails, legal-entity names or dropdown options differ between the
                   Sheets API read and the export (hard failure)

Match to sources (--expect): a JSON file, kept OUTSIDE this repo, listing what the sheet
should contain, taken from the sources of truth (NPPES, proposal, agreement, email thread):
  {"npis": {"1234567893": "Entity or person name"}, "entities": ["Legal Name LLC"],
   "emails": ["person@client.com"], "payers": ["Payer"], "facts": ["any exact text"]}
  MISSING          an expected item is not in the sheet
  UNEXPECTED       an NPI, legal entity or client email in the sheet that is not expected
                   (hard failure for NPIs and legal entities)

Usage:
  python3 -I scan_rfi.py SHEET.json --client "Client Name" [--client "Legal name"] \
      --domain clientdomain.com [--xlsx SHEET.xlsx] [--expect expect.json] \
      [--allow "Extra payer or vendor"]

Exit code 1 on any hard failure (FOREIGN_ORG, FOREIGN_DOMAIN, BAD_NPI, SOURCE_MISMATCH,
UNEXPECTED NPI or entity), so a caller can gate on it. Nothing is written to disk.
"""
import argparse
import difflib
import html
import json
import re
import sys
import zipfile

# Bare "PA"/"PC" are left out on purpose: in an RFI they mean prior auth far more often than
# "professional association", so they only count in their dotted form.
LEGAL_SUFFIX = re.compile(r"\b(LLC|L\.L\.C\.?|Inc\.?|Incorporated|Corp\.?|Corporation|PLLC|LLP|Ltd\.?|P\.C\.|P\.A\.|Co\.)(?=\W|$)")
ORG_WORD = re.compile(
    r"\b(ABA|Autism|Behavioral|Behavior|Therapy|Therapies|Clinic|Center|Centre|Health|Healthcare|"
    r"Group|Solutions|Services|Pediatrics|Partners|Associates|Academy|Institute|Agency|Network)\b", re.I)

# Organizations that legitimately appear in an RFI: payers, clearinghouses, EHRs, portals.
DEFAULT_ALLOW = [
    "medicaid", "medicare", "health first colorado", "aetna", "anthem", "bcbs", "blue cross", "blue shield",
    "cigna", "evernorth", "unitedhealthcare", "united healthcare", "uhc", "optum", "humana", "tricare",
    "kaiser", "molina", "centene", "ambetter", "wellcare", "magellan", "carelon", "beacon", "medica",
    "highmark", "elevance", "caresource", "amerigroup", "oscar", "oxford", "umr", "meritain", "aetna better health",
    "availity", "change healthcare", "waystar", "stedi", "office ally", "trizetto", "navinet",
    "centralreach", "central reach", "rethink", "catalyst", "theralytics", "aloha", "motivity", "ensora",
    "therapynotes", "simplepractice", "kareo", "athena", "nppes", "cms", "caqh",
    "solum", "getsolum",
]
# RFI vocabulary that contains org-looking words but is not a company.
GENERIC = [
    "home", "clinic", "school", "community", "telehealth", "office", "day care", "daycare",
    "group npi", "behavior analyst", "assistant behavior analyst", "behavior technician",
    "aba direct", "aba services", "aba therapy", "behavioral health", "mental health",
    "health plan", "health insurance", "place of service", "places of service",
]
ORG_PHRASE = re.compile(
    r"\b(?:[A-Z][A-Za-z'&.\-]+\s+){1,5}(?:ABA|Autism|Behavioral|Behavior|Therapy|Therapies|Clinic|Center|"
    r"Centre|Health|Healthcare|Group|Solutions|Services|Pediatrics|Partners|Associates|Academy|Institute|"
    r"Agency|Network)\b")
HEADER_HINT = re.compile(r"comment|source|question|note|detail|item|instruction|how to use", re.I)
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@([A-Za-z0-9.\-]+\.[A-Za-z]{2,})")
TEN = re.compile(r"(?<![\d-])(\d{10})(?![\d-])")
PLACEHOLDER_RE = re.compile(r"please (add|fill|complete)|\btbd\b|\btbc\b|\bxx+\b|lorem|placeholder|\[[^\]]*\]|<[^>]*>|\?\?", re.I)


def col(i):
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def npi_ok(n):
    """NPI check digit: Luhn over the prefix 80840 plus the 10 digits."""
    total = 0
    for idx, d in enumerate(int(c) for c in reversed("80840" + n)):
        if idx % 2 == 1:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def norm(s):
    return re.sub(r"[^a-z0-9 ]", " ", s.lower())


def scan_xlsx(path, check_text, flag, bucket):
    """Second read path: every string, number, dropdown, comment and name inside the .xlsx."""
    z = zipfile.ZipFile(path)
    names = z.namelist()

    def read(n):
        return z.read(n).decode("utf-8", "replace")

    def texts(xml, tag):
        return [html.unescape(re.sub(r"<[^>]+>", "", m)) for m in re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", xml, re.S)]

    shared = []
    if "xl/sharedStrings.xml" in names:
        for si in re.findall(r"<si>(.*?)</si>", read("xl/sharedStrings.xml"), re.S):
            shared.append(html.unescape("".join(re.findall(r"<t[^>]*>(.*?)</t>", si, re.S))))
    wb = read("xl/workbook.xml")
    sheet_names = re.findall(r'<sheet [^>]*name="([^"]+)"', wb)
    for st, nm in re.findall(r'<sheet [^>]*state="(hidden|veryHidden)"[^>]*name="([^"]+)"', wb):
        flag("HIDDEN", f"xlsx tab {nm}", f"tab is {st}")
    for dn in texts(wb, "definedName"):
        flag("NAMED_RANGE", "xlsx", dn)
        check_text("xlsx defined name", dn, "meta")

    for n in sorted(x for x in names if re.match(r"xl/worksheets/sheet\d+\.xml$", x)):
        idx = int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1))
        tab = sheet_names[idx - 1] if idx - 1 < len(sheet_names) else n
        xml = read(n)
        # Empty cells are self-closing (<c r="A1" s="3"/>); match them on their own so they
        # never swallow the next cell's value.
        for attrs, _, body in re.findall(r"<c\b([^>]*?)(/>|>(.*?)</c>)", xml, re.S):
            ref = (re.search(r'r="([A-Z]+\d+)"', attrs) or [None, "?"])[1]
            typ = (re.search(r't="(\w+)"', attrs) or [None, "n"])[1]
            where = f"xlsx {tab}!{ref}"
            f = re.search(r"<f[^>]*>(.*?)</f>", body, re.S)
            if f:
                check_text(where + " formula", html.unescape(f.group(1)), "meta")
            v = re.search(r"<v>(.*?)</v>", body, re.S)
            if typ == "s" and v:
                check_text(where, shared[int(v.group(1))], "meta")
            elif typ == "inlineStr":
                check_text(where, "".join(texts(body, "t")), "meta")
            elif typ in ("str", "e") and v:
                check_text(where, html.unescape(v.group(1)), "meta")
            elif v:
                try:
                    num = float(v.group(1))
                    if num.is_integer():
                        check_text(where, str(int(num)), "meta")
                except ValueError:
                    pass
        if re.search(r'<row [^>]*hidden="1"', xml) or re.search(r'<col [^>]*hidden="1"', xml):
            flag("HIDDEN", f"xlsx {tab}", "hidden rows or columns")
        for formula in texts(xml, "formula1") + texts(xml, "xm:f"):
            formula = formula.strip()
            if formula.startswith('"') and formula.endswith('"'):
                bucket["dropdown"].update(x.strip() for x in formula[1:-1].split(",") if x.strip())
            check_text(f"xlsx {tab} dropdown", formula.strip('"'), "meta")

    for n in names:
        if re.match(r"xl/(comments\d*|threadedComments/.*)\.xml$", n):
            for t in texts(read(n), "t") + texts(read(n), "text"):
                flag("COMMENT", f"xlsx {n}", t)
                check_text(f"xlsx comment {n}", t, "meta")
        if n.startswith("xl/drawings/") and n.endswith(".xml"):
            for t in texts(read(n), "a:t"):
                check_text(f"xlsx drawing {n}", t, "meta")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet_json")
    ap.add_argument("--client", action="append", required=True, help="client name variant; repeat")
    ap.add_argument("--domain", required=True, help="client email domain")
    ap.add_argument("--own-domain", action="append", default=["getsolum.com"])
    ap.add_argument("--allow", action="append", default=[], help="extra payer/vendor allowed to appear")
    ap.add_argument("--xlsx", help="the same sheet exported from Drive as .xlsx (second read path)")
    ap.add_argument("--expect", help="JSON of expected NPIs, entities, emails, payers, facts (keep outside the repo)")
    a = ap.parse_args()

    client = [norm(t).strip() for t in a.client]
    client_compact = [t.replace(" ", "") for t in client]
    allow = [norm(t).strip() for t in DEFAULT_ALLOW + a.allow]
    ok_domains = {a.domain.lower()} | {d.lower() for d in a.own_domain}

    data = json.load(open(a.sheet_json))
    data = data.get("content", data)
    flags = []
    # What each read path saw, for the cross-check and the match to sources.
    seen_by = {"api": {"npis": set(), "emails": set(), "entities": set(), "dropdown": set(), "text": []},
               "xlsx": {"npis": set(), "emails": set(), "entities": set(), "dropdown": set(), "text": []}}
    current = {"path": "api"}

    def flag(kind, where, text):
        flags.append((kind, where, str(text)[:140]))

    def foreign_org(text):
        """Return the offending text if it names an organization that is not allowed."""
        n = " " + norm(text) + " "
        compact = n.replace(" ", "")
        if any(c and (f" {c} " in n or c in compact) for c in client + client_compact):
            # Client named in the string; still check the rest of a list like "X LLC, Y LLC".
            parts = re.split(r"[;\n]|,(?=\s*[A-Z])", text)
            if len(parts) == 1:
                return None
            hits = [p for p in parts if foreign_org(p)]
            return "; ".join(hits) or None
        if LEGAL_SUFFIX.search(text):
            return text.strip()
        # A capitalized name ending in an org word ("Sunny Path ABA", "Bright Path Therapy").
        for m in ORG_PHRASE.finditer(text):
            phrase = " " + norm(m.group(0)) + " "
            for t in sorted(allow + GENERIC, key=len, reverse=True):
                phrase = phrase.replace(f" {t} ", " ")
            name_words = [w for w in phrase.split() if not ORG_WORD.fullmatch(w)]
            if name_words:
                return text.strip()
        return None

    def record(text):
        bucket = seen_by[current["path"]]
        bucket["text"].append(text)
        for m in TEN.finditer(text):
            if npi_ok(m.group(1)):
                bucket["npis"].add(m.group(1))
        for m in EMAIL_RE.finditer(text):
            bucket["emails"].add(m.group(0).lower())
        for part in re.split(r"[;\n]|,(?=\s*[A-Z])", text):
            if LEGAL_SUFFIX.search(part) and len(part) <= 80:
                bucket["entities"].add(" ".join(part.upper().split()))

    def check_text(where, text, kind_place, header=""):
        if not text:
            return
        record(text)
        hit = foreign_org(text)
        if hit:
            flag("FOREIGN_ORG", where, hit)
        for m in EMAIL_RE.finditer(text):
            dom = m.group(1).lower()
            if dom in ok_domains or any(dom.endswith("." + d) for d in ok_domains):
                continue
            close = difflib.SequenceMatcher(None, dom, a.domain.lower()).ratio()
            flag("DOMAIN_TYPO" if close >= 0.85 else "FOREIGN_DOMAIN", where, m.group(0))
        for m in TEN.finditer(text):
            n = m.group(1)
            h = header.lower()
            want = "NPI-2 (organization)" if "group" in h or "organization" in h else (
                "NPI-1 (individual)" if "individual" in h or "rendering" in h else "type unknown")
            if npi_ok(n):
                flag("NPI", where, f"{n}  expected {want}  [{header}]")
            elif "npi" in h:
                flag("BAD_NPI", where, f"{n} fails the NPI check digit")
        if kind_place == "data" and PLACEHOLDER_RE.search(text) and not HEADER_HINT.search(header):
            flag("PLACEHOLDER", where, text)

    print("TITLE:", data["properties"]["title"])
    check_text("spreadsheet title", data["properties"]["title"], "meta")
    for nr in data.get("namedRanges", []) or []:
        flag("NAMED_RANGE", "spreadsheet", nr.get("name"))
        check_text("named range", nr.get("name", ""), "meta")
    if data.get("developerMetadata"):
        check_text("developer metadata", json.dumps(data["developerMetadata"]), "meta")

    for sh in data["sheets"]:
        p = sh["properties"]
        t = p["title"]
        print(f"\n===== TAB '{t}'")
        if p.get("hidden"):
            flag("HIDDEN", t, "whole tab is hidden but still shared with the client")
        check_text(f"{t} (tab name)", t, "meta")
        for k in ("protectedRanges", "filterViews", "basicFilter", "developerMetadata"):
            if sh.get(k):
                check_text(f"{t} {k}", json.dumps(sh[k]), "meta")
        for cf in sh.get("conditionalFormats", []) or []:
            rule = cf.get("booleanRule") or cf.get("gradientRule") or {}
            for v in rule.get("condition", {}).get("values", []) or []:
                check_text(f"{t} conditional format", v.get("userEnteredValue", ""), "meta")

        for g in sh.get("data", []):
            r0, c0 = g.get("startRow", 0), g.get("startColumn", 0)
            hr = [r0 + i + 1 for i, m in enumerate(g.get("rowMetadata", []) or []) if m.get("hiddenByUser")]
            hc = [col(c0 + i) for i, m in enumerate(g.get("columnMetadata", []) or []) if m.get("hiddenByUser")]
            if hr:
                flag("HIDDEN", t, f"hidden rows {hr}")
            if hc:
                flag("HIDDEN", t, f"hidden columns {hc}")

            rows = g.get("rowData", []) or []
            grid = [[(v.get("formattedValue") or "").strip() for v in (row.get("values") or [])] for row in rows]

            def is_header(vals):
                filled = [v for v in vals if v]
                return len(filled) >= 3 and all(len(v) <= 45 and not re.fullmatch(r"[\d ,.$%-]+", v) for v in filled)

            # First header-like row, plus later ones that start a new section after a blank row.
            header_rows = []
            for i, vals in enumerate(grid):
                if is_header(vals) and (not header_rows or (i > 0 and not any(grid[i - 1]))):
                    header_rows.append(i)
            first_header = header_rows[0] if header_rows else None

            def header_for(ri, ci):
                for h in reversed([x for x in header_rows if x < ri]):
                    if ci < len(grid[h]) and grid[h][ci]:
                        return grid[h][ci]
                return ""

            dvs = {}
            data_rows = 0
            for ri, row in enumerate(rows):
                if first_header is not None and ri > first_header and ri not in header_rows and any(grid[ri]):
                    data_rows += 1
                for ci, v in enumerate(row.get("values", []) or []):
                    addr = f"{t}!{col(c0 + ci)}{r0 + ri + 1}"
                    hdr = header_for(ri, ci)
                    place = "data" if (first_header is not None and ri > first_header and ri not in header_rows
                                       and ci > 0) else "label"
                    uev = v.get("userEnteredValue", {}) or {}
                    fv = v.get("formattedValue") or ""
                    if "formulaValue" in uev:
                        check_text(addr + " formula", uev["formulaValue"], "meta", hdr)
                    if fv:
                        check_text(addr, fv, place, hdr)
                        # Sheets turns typed ranges like "5-8" or "3/4" into dates. The cell then
                        # holds a date serial, not what the client wrote.
                        if "numberValue" in uev and re.fullmatch(r"\d{1,2}[-/]\d{1,2}([-/]\d{2,4})?", fv) \
                                and place == "data":
                            flag("DATE_COERCED", addr, f"shows '{fv}' but stores {uev['numberValue']} (a date); "
                                 "the client probably typed a range or count")
                        if re.fullmatch(r"\s*\d+\s+of\s+\d+\s+completed\s*", fv, re.I) and "formulaValue" not in uev:
                            flag("HARDCODED_COUNT", addr, fv)
                    if v.get("note"):
                        flag("NOTE", addr, v["note"])
                        check_text(addr + " note", v["note"], "meta", hdr)
                    if v.get("hyperlink"):
                        check_text(addr + " link", v["hyperlink"], "meta", hdr)
                    if v.get("chipRuns"):
                        check_text(addr + " smart chip", json.dumps(v["chipRuns"]), "meta", hdr)
                    dv = v.get("dataValidation")
                    if dv:
                        cond = dv.get("condition", {})
                        vals = tuple(x.get("userEnteredValue", "") for x in cond.get("values", []) or [])
                        dvs.setdefault((ci, cond.get("type"), vals), []).append(ri)

            for (ci, typ, vals), rws in dvs.items():
                rng = f"{t}!{col(c0 + ci)}{r0 + min(rws) + 1}:{col(c0 + ci)}{r0 + max(rws) + 1}"
                print(f"  DROPDOWN {rng} ({len(rws)} cells) {typ} {list(vals)}")
                for v in vals:
                    # Excel stores a list as one comma-joined string, so compare comma-split parts.
                    seen_by["api"]["dropdown"].update(x.strip() for x in v.split(",") if x.strip())
                    check_text(rng + " dropdown option", v, "meta")
                if not header_for(min(rws), ci):
                    flag("HEADERLESS_DV", rng, "dropdown column has no header above it")
            if first_header is not None and data_rows == 0:
                flag("EMPTY_TAB", t, "headers but no data rows")

            # Status vs answer on the main RFI tab (STATUS / ANSWERS columns).
            if first_header is not None:
                hdrs = [h.upper() for h in grid[first_header]]
                if "STATUS" in hdrs and "ANSWERS" in hdrs:
                    si, ai = hdrs.index("STATUS"), hdrs.index("ANSWERS")
                    for ri in range(first_header + 1, len(grid)):
                        vals = grid[ri] + [""] * 10
                        status, answer, q = vals[si], vals[ai], vals[0]
                        where = f"{t}!row {r0 + ri + 1}"
                        if status == "Completed" and not answer:
                            flag("STATUS_MISMATCH", where, f"Completed, ANSWERS empty: {q}")
                        elif status.startswith("Pending") and answer:
                            flag("STATUS_MISMATCH", where, f"Pending, but answered: {answer}")

    if a.xlsx:
        current["path"] = "xlsx"
        scan_xlsx(a.xlsx, check_text, flag, seen_by["xlsx"])
        api, xl = seen_by["api"], seen_by["xlsx"]
        for key in ("npis", "emails", "entities", "dropdown"):
            only_api, only_xlsx = api[key] - xl[key], xl[key] - api[key]
            for v in sorted(only_api):
                flag("SOURCE_MISMATCH", f"{key}: Sheets API only", v)
            for v in sorted(only_xlsx):
                flag("SOURCE_MISMATCH", f"{key}: xlsx export only", v)
        print(f"\nDOUBLE CHECK: API saw {len(api['npis'])} NPIs, {len(api['entities'])} legal entities, "
              f"{len(api['dropdown'])} dropdown options; export saw {len(xl['npis'])}, {len(xl['entities'])}, "
              f"{len(xl['dropdown'])}.")

    if a.expect:
        exp = json.load(open(a.expect))
        sheet = seen_by["api"]
        alltext = "\n".join(sheet["text"] + seen_by["xlsx"]["text"]).lower()
        print("\n===== MATCH TO SOURCES")
        exp_npis = {str(k): v for k, v in (exp.get("npis") or {}).items()}
        for n, who in exp_npis.items():
            ok = n in sheet["npis"]
            print(f"  {'MATCH  ' if ok else 'MISSING'} NPI {n}  {who}")
            if not ok:
                flag("MISSING", "expected NPI", f"{n} {who}")
        for n in sorted(sheet["npis"] - set(exp_npis)):
            print(f"  UNEXPECTED NPI {n}")
            flag("UNEXPECTED", "NPI not in expected list", n)
        exp_ent = {" ".join(e.upper().split()) for e in exp.get("entities", [])}
        for e in sorted(exp_ent):
            ok = any(e in x for x in sheet["entities"])
            print(f"  {'MATCH  ' if ok else 'MISSING'} entity {e}")
            if not ok:
                flag("MISSING", "expected entity", e)
        # A sentence that mentions an expected entity ("Set up under X LLC") is not a new entity.
        for e in sorted(x for x in sheet["entities"] if not any(y in x for y in exp_ent)):
            print(f"  UNEXPECTED entity {e}")
            flag("UNEXPECTED", "legal entity not in expected list", e)
        exp_em = {e.lower() for e in exp.get("emails", [])}
        for e in sorted(exp_em):
            ok = e in sheet["emails"]
            print(f"  {'MATCH  ' if ok else 'MISSING'} email {e}")
            if not ok:
                flag("MISSING", "expected email", e)
        client_emails = {e for e in sheet["emails"] if e.endswith("@" + a.domain.lower())}
        for e in sorted(client_emails - exp_em):
            print(f"  UNEXPECTED email {e}")
            flag("UNEXPECTED_EMAIL", "client email not in expected list", e)
        for kind in ("payers", "facts"):
            for item in exp.get(kind, []):
                ok = item.lower() in alltext
                print(f"  {'MATCH  ' if ok else 'MISSING'} {kind[:-1]} {item}")
                if not ok:
                    flag("MISSING", f"expected {kind[:-1]}", item)

    print("\n===== FLAGS")
    order = ["FOREIGN_ORG", "FOREIGN_DOMAIN", "BAD_NPI", "SOURCE_MISMATCH", "UNEXPECTED", "MISSING",
             "UNEXPECTED_EMAIL", "DOMAIN_TYPO", "NPI", "HIDDEN", "NOTE", "COMMENT", "NAMED_RANGE",
             "DATE_COERCED", "STATUS_MISMATCH", "HARDCODED_COUNT", "PLACEHOLDER", "HEADERLESS_DV", "EMPTY_TAB"]
    seen = set()
    for kind, where, text in sorted(flags, key=lambda f: order.index(f[0])):
        if (kind, where, text) in seen:
            continue
        seen.add((kind, where, text))
        print(f"{kind:16} {where:44} {text}")
    hard = [f for f in flags if f[0] in ("FOREIGN_ORG", "FOREIGN_DOMAIN", "BAD_NPI", "SOURCE_MISMATCH")
            or (f[0] == "UNEXPECTED")]
    print(f"\n{len(seen)} flags, {len(hard)} hard failures.")
    print("RESULT:", "FAIL - fix every hard failure before the client sees this sheet" if hard
          else "PASS on automated checks. Still verify every NPI in NPPES and read the sheet by hand.")
    sys.exit(1 if hard else 0)


if __name__ == "__main__":
    main()
