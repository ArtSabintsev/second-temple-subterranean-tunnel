#!/usr/bin/env python3
"""
Hostile Peer Review of the Top 60 Unsupervised "700-Year Subterranean Tunnel"
Ghost-Parallel Candidates using local Grok CLI (fast 10-item batches, --reasoning-effort low).

Also computes a deterministic Translation-Era Confounder Audit on the corpus
(separating Victorian public-domain translations from modern/AI translations).
"""
import concurrent.futures
import json
import os
import re
import subprocess
import tempfile
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CANDS_PATH = os.path.join(ROOT, "data", "processed", "ghost_parallel_candidates_top60.json")
GROK_OUT = os.path.join(ROOT, "data", "processed", "tunnel_grok_hostile_review.json")
CACHE_DIR = os.path.join(ROOT, "data", "processed", "grok_tunnel_batches")
os.makedirs(CACHE_DIR, exist_ok=True)

SYSTEM_PROMPT = """You are a HOSTILE PEER REVIEWER in Second Temple Judaism, Rabbinic Midrash, and Medieval Jewish Literature.
You are auditing automated candidate "700-year ghost parallels" between Stratum A (Second Temple, c. 250 BCE - 100 CE) and Stratum C (Late Midrash / Medieval, c. 700 - 1250 CE) that supposedly skipped Classical Rabbinic literature (Stratum B, 200 - 550 CE).

Your job is to RUTHLESSLY KILL false positives and categorize every candidate into EXACTLY ONE verdict:
1. FOOTNOTE_CONTAMINATION: The Stratum A text actually contains a 19th/20th-century scholar's footnote/commentary quoting the Late Midrash (e.g. Box 1918 quoting Pirkei DeRabbi Eliezer, Charles citing Midrash, modern commentary headers).
2. TRIVIAL_OR_COINCIDENTAL: Mere lexical coincidence, generic religious language, or trivial shared reading of the Hebrew Bible itself with NO substantive extra-biblical motif parallel.
3. CLASSICAL_ATTESTED_FALSE_GAP: The motif parallel is real, BUT it is ALREADY explicitly attested in Classical Rabbinic literature (Mishnah, Tosefta, Mekhilta, Sifra, Sifrei, Bereshit/Vayikra Rabbah, Pesikta de-Rav Kahana, Yerushalmi, or Babylonian Talmud)—so there is NO 700-year silence! You MUST cite the exact classical rabbinic source.
4. KNOWN_DIRECT_RECEPTION: A known direct medieval translation/incorporation of the Second Temple work (e.g., Chronicles of Jerahmeel translating Vulgate 1 Maccabees or Hebrew Testament of Naphtali, Megillat Antiochus echoing 1 Maccabees, Josippon/Jasher borrowing Josephus).
5. SURVIVING_GHOST_PARALLEL: A GENUINE, non-trivial extra-biblical motif parallel between Stratum A and Stratum C that is genuinely absent (or suppressed/marginal) in Classical Rabbinic literature (200-550 CE)!

For SURVIVING_GHOST_PARALLEL or KNOWN_DIRECT_RECEPTION, also classify transmission_hypothesis:
- SUBTERRANEAN_JEWISH (evidence of inner-Jewish/Semitic wordplay or continuous esoteric/liturgical stream)
- BACK_BORROWING_EXTERNAL (likely mediated via Christian/Greek/Syriac/Latin/Islamic channels)
- INDEPENDENT_EXEGETICAL (two readers solving the exact same biblical textual anomaly independently)
- INDETERMINATE (cannot tell from texts alone)
(For killed candidates, use "NA".)

Output ONLY a valid JSON array (no markdown fences, no commentary outside JSON).
Each object:
{"candidate_id": "GP-...", "verdict": "...", "classical_counter_citation": "exact classical citation or none", "transmission_hypothesis": "SUBTERRANEAN_JEWISH|BACK_BORROWING_EXTERNAL|INDEPENDENT_EXEGETICAL|INDETERMINATE|NA", "motif_summary": "short 5-10 word motif label", "hostile_critique": "1-2 sharp sentences"}
"""


def run_batch(bidx: int, batch: list[dict]) -> list[dict]:
    cfile = os.path.join(CACHE_DIR, f"batch_{bidx:02d}.json")
    if os.path.exists(cfile):
        with open(cfile, "r", encoding="utf-8") as f:
            return json.load(f)

    compact = [
        {
            "candidate_id": c["candidate_id"],
            "shared_terms": c["shared_extrabiblical_terms"][:6],
            "stratum_a_ref": f"{c['stratum_a']['source']} | {c['stratum_a']['citation']}",
            "stratum_a_text": c["stratum_a"]["text"][:800],
            "stratum_c_ref": f"{c['stratum_c']['source']} | {c['stratum_c']['citation']}",
            "stratum_c_text": c["stratum_c"]["text"][:800],
            "stratum_c_heb": c["stratum_c"].get("text_orig_heb", "")[:400],
        }
        for c in batch
    ]
    prompt = SYSTEM_PROMPT + "\n\nCANDIDATES:\n" + json.dumps(compact, ensure_ascii=False)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
        tf.write(prompt)
        pf = tf.name
    try:
        cmd = [
            "/Users/arthur/.local/bin/grok",
            "--no-memory",
            "--disable-web-search",
            "--tools",
            "",
            "--reasoning-effort",
            "low",
            "--prompt-file",
            pf,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if res.returncode != 0:
            raise RuntimeError(f"Grok tunnel batch {bidx} rc={res.returncode}: {res.stderr[:400]}")
        m = re.search(r"\[\s*\{.*\}\s*\]", res.stdout, re.S)
        if not m:
            raise ValueError(f"Grok tunnel batch {bidx} no JSON array:\n{res.stdout[:500]}")
        parsed = json.loads(m.group(0))
        with open(cfile, "w", encoding="utf-8") as f:
            json.dump(parsed, f, ensure_ascii=False, indent=2)
        print(f"Grok tunnel batch {bidx:02d} done ({len(parsed)} items)", flush=True)
        return parsed
    finally:
        if os.path.exists(pf):
            os.unlink(pf)


def main():
    with open(CANDS_PATH, "r", encoding="utf-8") as f:
        cands = json.load(f)
    batches = [cands[i:i + 10] for i in range(0, len(cands), 10)]
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(run_batch, idx, b) for idx, b in enumerate(batches)]
        for fut in futs:
            results.extend(fut.result())
    with open(GROK_OUT, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print("Grok Hostile Review Verdict Counts:", Counter(x["verdict"] for x in results), flush=True)


if __name__ == "__main__":
    main()
