"""Count structural cues in a small, rights-cleared sample. Never persist proposal text."""
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
SOURCE = "https://www.ogrants.org/export.dat"
FIELDS = {"history", "research software", "k-13 education"}
PATTERNS = {
    "budget": r"\bbudget\b", "timeline_or_milestones": r"\b(?:timeline|milestones?)\b",
    "deliverables": r"\bdeliverables?\b", "evaluation": r"\bevaluat(?:e|ed|ion|ing)\b",
    "prior_work": r"\b(?:prior work|previous work|preliminary (?:work|results|data))\b",
}


def main():
    data = urlopen(SOURCE, timeout=25).read().decode("utf-8-sig")
    findings = []
    for r in csv.DictReader(io.StringIO(data), delimiter="|"):
        if r["discipline"].strip().lower() not in FIELDS:
            continue
        link = re.search(r"<(https://www\.ogrants\.org/proposals/[^>]+?\.pdf)>",r["link"],re.I)
        if not link:
            continue
        # Only author-shared PDFs hosted by OGrants under its CC BY 4.0 policy.
        from urllib.parse import quote
        uri = quote(link.group(1), safe=":/%-._~")
        pdf = urlopen(uri, timeout=30).read(32_000_000)
        if not pdf.startswith(b"%PDF"):
            raise ValueError("Unrecognized source document")
        task = subprocess.run(["pdftotext", "-", "-"], input=pdf, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, check=True,timeout=25)
        words = " ".join(task.stdout.decode("utf-8",errors="replace").lower().split())
        findings.append({
            "proposal_id": hashlib.sha256(r["id"].encode()).hexdigest()[:20],
            "text_extracted": len(words)>200,
            "cues": [name for name,pattern in PATTERNS.items() if re.search(pattern,words)],
        })
    report = {"documents":len(findings), "readable":sum(x["text_extracted"] for x in findings),
              "counts":{k:sum(k in x["cues"] for x in findings) for k in PATTERNS},
              "cases":findings}
    (ROOT/"proposal-signals.json").write_text(json.dumps(report,indent=2)+"\n")
    print(report["documents"],report["readable"],report["counts"])

if __name__=="__main__":
    main()
