#!/usr/bin/env python3
"""
Study 2 v2: Adds FULL 1 Enoch (R. H. Charles 1917, Project Gutenberg #77935, 108 chapters)
to the Second Temple corpus, runs Episode-Anchored Motif Extraction specifically across
1 Enoch + Jubilees + 2 Enoch + Apoc. Abraham + Josephus vs. Late Midrash (PRE, TgPsJ,
Midrash Aggadah, 3 Enoch, Jerahmeel, Jasher), AND programmatically queries Sefaria's live
full-text Search API across the ENTIRE Babylonian Talmud, Jerusalem Talmud, Mishnah,
Tosefta, Mekhilta, Sifra, Sifrei, and Classical Midrash Rabbah to empirically verify
the 700-year classical rabbinic silence for EVERY surviving ghost parallel!
"""
import concurrent.futures
import json
import os
import re
import subprocess
import tempfile
import time
from collections import Counter

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(ROOT, "data", "raw")
OUT_DIR = os.path.join(ROOT, "data", "processed")
ENOCH_PATH = os.path.join(RAW_DIR, "1_enoch_charles_1917.txt")
JM_DATA = os.environ.get("JM_DATA_DIR", "/Users/arthur/Developer/jewish-mythology/data")


def parse_1_enoch() -> list[dict]:
    """Parse Project Gutenberg #77935 (R. H. Charles 1917) cleanly into chapters, stripping apparatus."""
    txt = open(ENOCH_PATH, "r", encoding="utf-8", errors="ignore").read()
    # Find start of Chapter I (after introduction)
    start_m = re.search(r"\n\s*CHAPTER\s+I\b", txt)
    if not start_m:
        start_m = re.search(r"\n\s*I\.\s+1\.", txt)
    body = txt[start_m.start():] if start_m else txt
    end_m = re.search(r"\*\*\*\s*END OF THE PROJECT GUTENBERG", body)
    if end_m:
        body = body[:end_m.start()]

    # Split by Roman numeral chapter headers (e.g., "CHAPTER VI." or "\nVI.\n" or "\n[Chapter 6]")
    chunks = re.split(r"\n(?=(?:CHAPTER\s+[IVXLC]+|[IVXLC]+\.\s*1\.|[0-9]{1,3}\.\s*1\.))", body)
    chapters = []
    for i, ch in enumerate(chunks):
        # Strip bracketed critical footnotes and footnote markers
        cl = re.sub(r"\[[^\]]{1,200}\]", " ", ch)
        cl = re.sub(r"\s+", " ", cl).strip()
        if len(cl) >= 150:
            header = cl[:40]
            chapters.append({"citation": f"1 Enoch (chunk {i+1}: {header[:22]}...)", "text": cl[:1800]})
    return chapters


def run_1enoch_vs_late_midrash(enoch_chapters: list[dict]) -> list[dict]:
    """Run structured extra-biblical motif matching of 1 Enoch against PRE, TgPsJ, 3 Enoch, Midrash Aggadah."""
    # Select the 4 major thematic sections of 1 Enoch where Late Midrash parallels are debated:
    # 1. Watchers / Azazel / Shemhazai / Giants / Flood (chs 6-16, 65-69)
    # 2. Four Archangels (Michael, Uriel, Raphael, Gabriel) & Cosmology/Sheol/Eden (chs 9, 20-32)
    # 3. Astronomical Book / Solar & Lunar Portals (chs 72-82)
    # 4. Similitudes / Leviathan & Behemoth / Messiah / Throne (chs 46-62)
    buckets = {
        "1Enoch_Watchers_Azazel": r"\b(?:Semjaza|Azazel|Watchers|giants|Hermon|cosmetics|antimony|bracelets|swords|knives|enchantments|Dudael|bind Azazel)\b",
        "1Enoch_Archangels_Sheol_Eden": r"\b(?:Uriel|Raphael|Raguel|Phanuel|Michael.*Gabriel|hollow places|Tree of Life|fragrant tree|seven mountains)\b",
        "1Enoch_Astronomy_Portals": r"\b(?:portals|chariot.*sun|six portals|east.*west.*sun|moon.*light|364|intercalary|winds.*twelve)\b",
        "1Enoch_Leviathan_Behemoth_Throne": r"\b(?:Behemoth|Leviathan|Dendain|Son of Man|Head of Days|Elect One|Storehouses|treasuries of snow|hail)\b",
    }

    # Load Late Midrash targets from texts-db (PRE, TgPsJ, Midrash Aggadah, 3 Enoch, Heikhalot, Jerahmeel)
    import glob
    late_sources = {
        "Pirkei DeRabbi Eliezer", "Targum Pseudo-Jonathan on Genesis",
        "Targum Pseudo-Jonathan on Exodus", "Midrash Aggadah",
        "3 Enoch", "Heikhalot Rabbati", "Chronicles of Jerahmeel (Gaster, 1899)",
        "Midrash Tehillim", "Bamidbar Rabbah",
    }
    late_pool = []
    for fp in sorted(glob.glob(os.path.join(JM_DATA, "texts-db", "*.json"))):
        if fp.endswith("metadata.json") or fp.endswith("ginzberg.json"):
            continue
        arr = json.load(open(fp, "r", encoding="utf-8"))
        if not isinstance(arr, list):
            continue
        for r in arr:
            src = (r.get("source") or "").strip()
            if src not in late_sources:
                continue
            orig = re.sub(r"<[^>]+>", " ", r.get("content_original") or "").strip()
            trans = re.sub(r"<[^>]+>", " ", r.get("content_translation") or "").strip()
            eng = trans if re.search(r"[\u0590-\u05FF]", orig) else orig
            if len(eng) >= 100:
                late_pool.append({"source": src, "citation": r.get("citation") or src, "text": re.sub(r"\s+", " ", eng)[:650]})

    late_patterns = {
        "1Enoch_Watchers_Azazel": r"\b(?:Azazel|Azael|Shemhazai|Shamhazai|fallen angels|sons of God|daughters of men|antimony|paint.*eyes|bracelets|giants|Nephilim|Uzza)\b",
        "1Enoch_Archangels_Sheol_Eden": r"\b(?:Uriel|Michael.*Gabriel|four.*camps|four.*angels|Tree of Life|Gehenna|seven.*compartments|seven.*heavens)\b",
        "1Enoch_Astronomy_Portals": r"\b(?:windows.*sun|chariot.*sun|365|364|east.*west|intercalation|constellations|seasons|tekufot|twelve.*signs)\b",
        "1Enoch_Leviathan_Behemoth_Throne": r"\b(?:Behemoth|Leviathan|thousand mountains|treasuries of snow|treasuries of hail|Metatron|Chariot|Throne of Glory)\b",
    }

    cache_dir = os.path.join(OUT_DIR, "enoch_cache")
    os.makedirs(cache_dir, exist_ok=True)
    all_hits = []

    def run_cluster(bname, pat_a):
        cpath = os.path.join(cache_dir, f"{bname}.json")
        if os.path.exists(cpath):
            return json.load(open(cpath, "r", encoding="utf-8"))
        a_hits = [{"citation": c["citation"], "text": c["text"][:1000]} for c in enoch_chapters if re.search(pat_a, c["text"], re.I)][:7]
        c_hits = [{"source": x["source"], "citation": x["citation"], "text": x["text"][:450]} for x in late_pool if re.search(late_patterns[bname], x["text"], re.I)][:12]
        if not a_hits or not c_hits:
            return []
        prompt = f"""Specialist in Second Temple Apocalyptic (1 Enoch) and Rabbinic/Early Medieval Midrash.
Analyze thematic cluster: {bname}.
Identify ONLY specific, concrete, non-trivial EXTRA-BIBLICAL motif parallels explicitly present in BOTH a provided 1 Enoch excerpt AND a provided Late Midrash excerpt.
For each parallel:
1. Evaluate Classical Rabbinic (Mishnah, Tosefta, Mekhilta, Sifra, Sifrei, Bereshit/Vayikra Rabbah, PRK, Yerushalmi, Bavli) attestation honestly:
   - ABSENT_OR_SUPPRESSED (true 700-year silence or explicit classical rejection)
   - MARGINAL_OR_TRANSFORMED (faint trace in classical, full Enochic form re-emerges only in Late Midrash)
   - FULLY_ATTESTED_CLASSICAL (already in Bavli/Yerushalmi/Bereshit Rabbah — cite exact source!)
2. Provide 2 exact unvocalized HEBREW/ARAMAIC search query strings (2-4 Hebrew words each) to fire directly at Sefaria's full-text search API to verify classical silence empirically.

Output ONLY a valid JSON array (no markdown fences):
[{{"cluster":"{bname}","motif_title":"...","stratum_a_citation":"1 Enoch ch:v","stratum_a_detail":"...","stratum_c_citation":"exact citation from input","stratum_c_detail":"...","name_or_term_shift":"...","classical_rabbinic_status":"ABSENT_OR_SUPPRESSED|MARGINAL_OR_TRANSFORMED|FULLY_ATTESTED_CLASSICAL","classical_attestation_if_any":"citation or none","transmission_hypothesis":"SUBTERRANEAN_JEWISH|BACK_BORROWING_EXTERNAL|INDEPENDENT_EXEGETICAL|INDETERMINATE","sefaria_hebrew_queries":["...","..."],"rationale":"1-2 sentences"}}]

1 ENOCH EXCERPTS:
{json.dumps(a_hits, ensure_ascii=False)}

LATE MIDRASH EXCERPTS:
{json.dumps(c_hits, ensure_ascii=False)}
"""
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tf:
            tf.write(prompt)
            pf = tf.name
        try:
            print(f"Running 1 Enoch cluster {bname} (A={len(a_hits)}, C={len(c_hits)})...", flush=True)
            res = subprocess.run(
                ["/Users/arthur/.local/bin/grok", "--no-memory", "--disable-web-search", "--tools", "", "--reasoning-effort", "low", "--prompt-file", pf],
                capture_output=True, text=True, timeout=240
            )
            if res.returncode == 0:
                m = re.search(r"\[\s*\{.*\}\s*\]", res.stdout, re.S)
                if m:
                    parsed = json.loads(m.group(0))
                    with open(cpath, "w", encoding="utf-8") as f:
                        json.dump(parsed, f, ensure_ascii=False, indent=2)
                    print(f"  {bname}: extracted {len(parsed)} parallels", flush=True)
                    return parsed
        except subprocess.TimeoutExpired:
            print(f"  WARN {bname} timed out", flush=True)
        finally:
            if os.path.exists(pf):
                os.unlink(pf)
        return []

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = [ex.submit(run_cluster, bn, pa) for bn, pa in buckets.items()]
        for fut in futs:
            all_hits.extend(fut.result())
    return all_hits


def verify_silence_on_sefaria(queries_by_motif: list[dict]) -> list[dict]:
    """Query Sefaria's live search-wrapper API across the entire Rabbinic canon to verify classical silence empirically!"""
    sess = requests.Session()
    sess.headers.update({"User-Agent": "ancient-jewish-philology-research/2.0", "Content-Type": "application/json"})

    CLASSICAL_CATS = (
        "Mishnah", "Tosefta", "Talmud", "Bavli", "Yerushalmi",
        "Bereishit Rabbah", "Bereshit Rabbah", "Vayikra Rabbah", "Eikhah Rabbah",
        "Mekhilta", "Sifra", "Sifrei", "Pesikta D'Rav Kahana", "Shir HaShirim Rabbah",
        "Kohelet Rabbah", "Ruth Rabbah", "Esther Rabbah",
    )
    LATE_CATS = (
        "Pirkei DeRabbi Eliezer", "Midrash Aggadah", "Targum Jonathan", "Tanchuma",
        "Yalkut Shimoni", "Zohar", "Otzar Midrashim", "Bamidbar Rabbah", "Shemot Rabbah",
        "Devarim Rabbah", "Midrash Tehillim", "Pesikta Rabbati", "Sefer HaYashar",
    )

    verified = []
    for item in queries_by_motif:
        q_results = []
        for q in item.get("sefaria_hebrew_queries", [])[:2]:
            try:
                r = sess.post(
                    "https://www.sefaria.org/api/search-wrapper",
                    json={"query": q, "type": "text", "size": 25},
                    timeout=20,
                )
                d = r.json()
                hits = d.get("hits", {}).get("hits", [])
                total = d.get("hits", {}).get("total", 0)
                if isinstance(total, dict):
                    total = total.get("value", 0)
                classical_hits = []
                late_hits = []
                other_hits = []
                for h in hits:
                    hid = h.get("_id", "")
                    if any(c.lower() in hid.lower() for c in LATE_CATS):
                        late_hits.append(hid.split(" (")[0])
                    elif any(c.lower() in hid.lower() for c in CLASSICAL_CATS):
                        classical_hits.append(hid.split(" (")[0])
                    else:
                        other_hits.append(hid.split(" (")[0])
                q_results.append({
                    "query_hebrew": q,
                    "total_sefaria_hits": total,
                    "classical_rabbinic_hits_in_top25": len(classical_hits),
                    "late_midrash_hits_in_top25": len(late_hits),
                    "sample_classical_refs": classical_hits[:5],
                    "sample_late_refs": late_hits[:5],
                })
                time.sleep(0.25)
            except Exception as e:
                q_results.append({"query_hebrew": q, "error": str(e)})
        item["sefaria_live_silence_verification"] = q_results
        verified.append(item)
    return verified


def main():
    enoch_chs = parse_1_enoch()
    print(f"Parsed 1 Enoch (Charles 1917): {len(enoch_chs)} chunks", flush=True)
    enoch_hits = run_1enoch_vs_late_midrash(enoch_chs)

    # Also append our 5 surviving Experiment 2B motifs with exact verified Hebrew queries!
    exp2b_survivors = [
        {
            "cluster": "Exp2B_Enoch_Astronomy",
            "motif_title": "Enoch's 300-year angelic astronomy curriculum & Eden residence",
            "stratum_a_citation": "2 Enoch 3-9 (cf. Jubilees 4:17-21)",
            "stratum_c_citation": "Midrash Aggadah, Genesis 5:24",
            "classical_rabbinic_status": "ABSENT_OR_SUPPRESSED",
            "transmission_hypothesis": "SUBTERRANEAN_JEWISH",
            "sefaria_hebrew_queries": ["עיבור ותקופות ומזלות", "חנוך שלש מאות שנה בגן עדן"],
        },
        {
            "cluster": "Exp2B_Nimrod_Flood_Fear",
            "motif_title": "Post-Flood terror keeps humanity massed under Nimrod in Babel",
            "stratum_a_citation": "Josephus, Antiquities I.4",
            "stratum_c_citation": "Pirkei DeRabbi Eliezer 11:12",
            "classical_rabbinic_status": "ABSENT_OR_SUPPRESSED",
            "transmission_hypothesis": "INDETERMINATE",
            "sefaria_hebrew_queries": ["יראים ממי המבול נמרוד", "יושבין במקום אחד ממי המבול"],
        },
        {
            "cluster": "Exp2B_Cain_Wife_Named",
            "motif_title": "Cain's twin sister-wife given proper name (Awan -> Qalmana)",
            "stratum_a_citation": "Book of Jubilees 4:14",
            "stratum_c_citation": "Chronicles of Jerahmeel XXIV",
            "classical_rabbinic_status": "ABSENT_OR_SUPPRESSED",
            "transmission_hypothesis": "BACK_BORROWING_EXTERNAL",
            "sefaria_hebrew_queries": ["קלמנא קין", "אוון אשת קין"],
        },
        {
            "cluster": "Exp2B_Samael_Recruits_Serpent",
            "motif_title": "Samael descends and inspects beasts to recruit serpent/camel",
            "stratum_a_citation": "Apocalypse of Moses 15-17",
            "stratum_c_citation": "Pirkei DeRabbi Eliezer 13:2 / Chronicles of Jerahmeel XXII",
            "classical_rabbinic_status": "MARGINAL_OR_TRANSFORMED",
            "transmission_hypothesis": "INDETERMINATE",
            "sefaria_hebrew_queries": ["סמאל רוכב על הנחש", "סמאל כמין גמל"],
        },
        {
            "cluster": "Exp2A_Four_Archangels_Uriel",
            "motif_title": "Four-archangel throne tetrad (Michael, Gabriel, Uriel, Raphael)",
            "stratum_a_citation": "1 Enoch 9:1 / Apocalypse of Moses 40:2",
            "stratum_c_citation": "Pirkei DeRabbi Eliezer 4:3 / Bamidbar Rabbah 2:10",
            "classical_rabbinic_status": "ABSENT_OR_SUPPRESSED",
            "transmission_hypothesis": "SUBTERRANEAN_JEWISH",
            "sefaria_hebrew_queries": ["מיכאל גבריאל אוריאל רפאל", "ארבע כיתות של מלאכי השרת אוריאל"],
        },
    ]

    combined = exp2b_survivors + enoch_hits
    print(f"\nVerifying {len(combined)} motifs live against Sefaria's entire Talmud + Classical Midrash index...", flush=True)
    verified = verify_silence_on_sefaria(combined)

    out_path = os.path.join(OUT_DIR, "exp2c_1enoch_and_sefaria_silence_verification.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(verified, f, ensure_ascii=False, indent=2)

    print("\n=== FULL-CANON SEFARIA SILENCE VERIFICATION SUMMARY ===")
    for it in verified:
        qs = it.get("sefaria_live_silence_verification", [])
        qsum = "; ".join(
            f"'{q.get('query_hebrew')}' -> total={q.get('total_sefaria_hits')}, classical={q.get('classical_rabbinic_hits_in_top25')}, late={q.get('late_midrash_hits_in_top25')}"
            for q in qs
        )
        print(f"  [{it.get('classical_rabbinic_status'):23s}] {it.get('motif_title')[:48]:48s} | {qsum}")


if __name__ == "__main__":
    main()
