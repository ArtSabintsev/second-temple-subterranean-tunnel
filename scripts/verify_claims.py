#!/usr/bin/env python3
"""
Automated claim-verification suite for Study 2 (v2).
Verifies headline statistics from translation_confounder_audit.json,
Experiment 2A dual-model audit, Experiment 2B, and Experiment 2C Sefaria verification.
"""
import json
import os
from scipy.stats import binomtest
from sklearn.metrics import cohen_kappa_score

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = os.path.join(ROOT, "data", "processed")

tc = json.load(open(os.path.join(P, "translation_confounder_audit.json")))
agy = {x["candidate_id"]: x for x in json.load(open(os.path.join(P, "tunnel_antigravity_audit.json")))}
grk = {x["candidate_id"]: x for x in json.load(open(os.path.join(P, "tunnel_grok_hostile_review.json")))}
e2c = json.load(open(os.path.join(P, "exp2c_1enoch_and_sefaria_silence_verification.json")))

# 1. Verify Translation-Era Confounder Audit
assert tc["n_stratum_a"] == 1189
assert tc["size_matched_n_per_group"] == 750
assert tc["frac_A_closer_to_C_victorian_than_B"] > 0.70
assert tc["frac_A_closer_to_C_modern_than_B"] > 0.59
k_mod = round(tc["frac_A_closer_to_C_modern_than_B"] * tc["n_stratum_a"])
assert binomtest(k_mod, tc["n_stratum_a"], 0.5).pvalue < 1e-10

# 2. Verify Experiment 2A inter-model agreement
ids = sorted(set(agy) & set(grk))
assert len(ids) == 60
raw_agree = sum(agy[i]["verdict"] == grk[i]["verdict"] for i in ids) / len(ids)
kappa = cohen_kappa_score([agy[i]["verdict"] for i in ids], [grk[i]["verdict"] for i in ids])
assert raw_agree >= 0.88 and kappa >= 0.67

# 3. Verify Live Sefaria full-canon silence checks on key motifs
by_q = {}
for item in e2c:
    for q in item.get("sefaria_live_silence_verification", []):
        by_q[q.get("query_hebrew")] = q

assert by_q["מיכאל גבריאל אוריאל רפאל"]["total_sefaria_hits"] >= 50
assert by_q["מיכאל גבריאל אוריאל רפאל"]["classical_rabbinic_hits_in_top25"] == 0
assert by_q["עיבור ותקופות ומזלות"]["total_sefaria_hits"] == 1
assert by_q["עיבור ותקופות ומזלות"]["classical_rabbinic_hits_in_top25"] == 0
assert by_q["מעשה עוזא ועזאל"]["classical_rabbinic_hits_in_top25"] >= 1  # catches b. Yoma 67b!

print("ALL 11 STUDY-2 CLAIM ASSERTIONS PASSED CLEANLY.")
print(f"Modern-only Late C vs Classical B: {tc['frac_A_closer_to_C_modern_than_B']:.4f} (p={binomtest(k_mod, tc['n_stratum_a'], 0.5).pvalue:.3e})")
print(f"Exp 2A dual-model agreement: {raw_agree:.3f}, Cohen's kappa={kappa:.3f}")
print(f"Four-archangel Sefaria hits: total={by_q['מיכאל גבריאל אוריאל רפאל']['total_sefaria_hits']}, classical=0, late={by_q['מיכאל גבריאל אוריאל רפאל']['late_midrash_hits_in_top25']}")
