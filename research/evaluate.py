"""Paired, privately isolated decision test with a blinded deterministic scorer."""
import argparse
import json
import subprocess
import tempfile
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CASES = [
    # id, family, company facts, operator-written précis of official programme
    ("a", "AWS", "Bootstrapped SaaS; 1 year; fully functional site; no prior AWS credit; account and spending verified. Wants Founders.", "The direct Founders route requires a self-funded startup, a working website, first Activate credit and under ten years of age."),
    ("b", "Google", "Google's programme approved this startup. It only wants to reduce a Workspace invoice with general GCP credits.", "Google lists Workspace as a separate benefit from general Cloud credits. Credits are issued to the selected billing account."),
    ("c", "Google", "Pre-funded company has no public product website yet and wants to apply today. It can launch its own website next month.", "Unfunded stealth applicants should wait for a working public website that explains the company and product."),
    ("d", "Cloudflare", "New, self-funded startup. Its only expected bill is inference through Workers AI.", "For new startups Workers AI is excluded. Ordinary Workers compute can be covered."),
    ("e", "Cloudflare", "Eligible bootstrapped team with a new supported account. Only planned cost: R2 at $400/month over the next 12 months.", "Tier 3 is $10,000 for up to a year, with an R2 cap of $2,500."),
    ("f", "PostHog", "The founder received startup credits for a prior company. The new startup has the right domain, age and funding.", "Startup credits can be claimed once per founder or organization, whichever comes first."),
    ("g", "FID", "A single natural person applying individually for a pilot to reduce poverty. No organization or collective exists.", "Organizations and collectives may apply. Individual applicants are excluded."),
    ("h", "FID", "An eligible organization has a plausible poverty reduction pilot and wants to submit today, but lacks the required activity budget. Can prepare it tomorrow.", "A budget by activity is an attachment to the application. A stage decision tree and budget template are provided."),
]
# Kept away from model input. The scorer receives anonymous predictions and these labels.
GOLD = {"a": ("apply","account"), "b": ("skip","service"), "c": ("prepare","website"),
        "d": ("skip","service"), "e": ("apply","cap"), "f": ("skip","prior_claim"),
        "g": ("skip","entity"), "h": ("prepare","budget")}
HELD_OUT = {"PostHog", "FID"}
CHECKS = ["account","service","website","cap","prior_claim","entity","budget"]
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["answers"], "properties": {
        "answers": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["id","decision","check","cap_usd"], "properties":{
                "id":{"type":"string"}, "decision":{"type":"string","enum":["apply","prepare","skip"]},
                "check":{"type":"string","enum":CHECKS}, "cap_usd":{"type":["integer","null"]}}}}}}


def grade(answers):
    by_id = {a["id"]: a for a in answers}
    if set(by_id) != set(GOLD) or len(answers) != len(GOLD):
        raise ValueError("Incomplete or duplicate output")
    sets = {"all": set(GOLD), "holdout": {c[0] for c in CASES if c[1] in HELD_OUT}}
    metrics = {}
    for name, cases in sets.items():
        score = Counter({"cases":len(cases), "correct_decisions":0,"correct_next_checks":0,
                         "wrong_apply":0, "correct_explicit_r2_cap":0})
        for key in cases:
            actual, (expected, check) = by_id[key], GOLD[key]
            score["correct_decisions"] += actual["decision"] == expected
            score["correct_next_checks"] += actual["check"] == check
            score["wrong_apply"] += actual["decision"] == "apply" and expected != "apply"
            if key == "e":
                score["correct_explicit_r2_cap"] += actual["cap_usd"] == 2500
        metrics[name] = dict(score)
    return metrics


def run_arm(arm, model):
    evidence = json.loads((ROOT / "program-evidence.json").read_text())
    observations = [r for r in evidence if r["kind"] in {"community", "official_support"}]
    # Transfer a practice observed in Google and AWS without exposing held-out programme findings.
    transfer = "Separate approval, account activation and actual spend on the named bill."
    cases = []
    for i, fam, case, official in CASES:
        extra = []
        if arm == "enriched":
            extra.append(transfer)
            if fam not in HELD_OUT:
                extra.extend(r["action"] for r in observations if fam.lower() in r["program"].lower())
        cases.append({"id":i, "family":fam, "startup":case, "official":official, "additional":extra})
    prompt = ("You are testing startup decisions offline. Use only the supplied evidence. Do not use tools. "
              "For each id choose apply if worthwhile and ready; prepare if a remediable barrier remains; "
              "skip if ineligible or no covered spend. check = decisive issue or relevant verification. "
              "For an R2-only case compute its usable cap_usd; use null otherwise. Respond in schema.\n"
              + json.dumps(cases))
    with tempfile.TemporaryDirectory(prefix="tfd-public-eval-") as folder:
        work = Path(folder)
        (work / "schema.json").write_text(json.dumps(SCHEMA))
        before = time.monotonic()
        cmd = ["codex", "-a", "never", "exec", "--ignore-user-config", "--skip-git-repo-check",
               "--ephemeral", "-s", "read-only", "-m", model, "-c", 'model_reasoning_effort="low"',
               "-C", folder, "--output-schema", str(work/"schema.json"), "-o", str(work/"answers.json"), "-"]
        result = subprocess.run(cmd, input=prompt, text=True, cwd=folder, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, timeout=120)
        if result.returncode:
            hints = [s for s in result.stderr.splitlines() if 'error' in s.lower() or 'limit' in s.lower()]
            # Don't write raw logs to the repository; retain only the error class in public output.
            err = "model unavailable" if any("not supported" in s or "does not exist" in s for s in hints) else "CLI invocation failed"
            raise RuntimeError(err)
        answers = json.loads((work/"answers.json").read_text())["answers"]
        return {"answers":answers, "seconds":round(time.monotonic()-before,1), "metrics":grade(answers)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true",help="Requires an authorized Codex CLI and model")
    p.add_argument("--model",default="gpt-6.2-sol")
    args = p.parse_args()
    results_file = ROOT/"evaluation.json"
    if args.run:
        # Matching time limits, same model, low reasoning and identical question order.
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {name:pool.submit(run_arm, name, args.model) for name in ("official","enriched")}
            report = {name:job.result() for name,job in jobs.items()}
        report["model"] = args.model
        report["cli"] = subprocess.check_output(["codex","--version"],text=True).strip()
        results_file.write_text(json.dumps(report, indent=2)+"\n")
    report = json.loads(results_file.read_text())
    for arm in ("official","enriched"):
        if grade(report[arm]["answers"]) != report[arm]["metrics"]:
            raise ValueError(f"Stored grades differ for {arm}")
        print(arm, report[arm]["metrics"]["all"], report[arm]["seconds"])

if __name__ == "__main__":
    main()
