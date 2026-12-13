#!/usr/bin/env python3
"""
Translation-Era Confounder Audit for Study 2.

Tests whether the corpus-wide finding (70.9% of Second Temple extra-biblical passages
match Late Midrash Stratum C more closely than Classical Rabbinic Stratum B) is driven
by Victorian public-domain translation diction (e.g. Charles 1913 / Friedlander 1916 /
Etheridge 1862 / Gaster 1899) rather than genuine literary affinity.

Splits Stratum C into:
  - C_modern_ai: Hebrew-original sources translated with modern English (Midrash Aggadah,
    Midrash Tanchuma Buber, Midrash Shmuel, Pesikta Rabbati, Tanna DeBei Eliyahu, Midrash Mishlei)
  - C_victorian_pd: Victorian/pre-1929 English translations (Pirkei DeRabbi Eliezer,
    Targum Pseudo-Jonathan, Chronicles of Jerahmeel, Book of Jasher)

Compares Stratum A against equal-sized subsamples of Stratum B, C_modern_ai, and C_victorian_pd.
"""
import json
import os
import re
from collections import Counter

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_and_mine_tunnel import load_stratified_corpus, load_tanakh_chapters, EXTRA_BOILERPLATE, WORD_RE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(ROOT, "data", "processed", "translation_confounder_audit.json")

C_VICTORIAN = {
    "Pirkei DeRabbi Eliezer",
    "Targum Pseudo-Jonathan on Genesis",
    "Targum Pseudo-Jonathan on Exodus",
    "Chronicles of Jerahmeel (Gaster, 1899)",
    "Book of Jasher",
    "Targum Sheni on Esther",
}
C_MODERN = {
    "Midrash Aggadah",
    "Midrash Tanchuma Buber, Noach",
    "Midrash Tanchuma Buber, Vayera",
    "Midrash Tanchuma Buber, Bereshit",
    "Midrash Tanchuma Buber, Lekh Lekha",
    "Midrash Tanchuma",
    "Midrash Tehillim",
    "Midrash Shmuel",
    "Pesikta Rabbati",
    "Aggadat Bereshit",
    "Shemot Rabbah",
    "Bamidbar Rabbah",
    "Devarim Rabbah",
    "Tanna DeBei Eliyahu Rabbah",
}

def main():
    chap_texts, chap_wordsets, common_biblical = load_tanakh_chapters()
    records = load_stratified_corpus()
    base_stop = common_biblical | EXTRA_BOILERPLATE

    tanakh_vec = TfidfVectorizer(min_df=2, max_df=0.6, token_pattern=r"(?u)\b[a-zA-Z]{3,}\b", sublinear_tf=True)
    X_chap = normalize(tanakh_vec.fit_transform(chap_texts), norm="l2")
    X_rec_bible = normalize(tanakh_vec.transform([r["text_en"] for r in records]), norm="l2")

    valid_records = []
    residual_texts = []
    for start in range(0, len(records), 2000):
        end = min(start + 2000, len(records))
        sim_chunk = (X_rec_bible[start:end] @ X_chap.T).toarray()
        for i in range(end - start):
            row = sim_chunk[i]
            top3 = np.argpartition(row, -3)[-3:]
            local_bible = set()
            for ci in top3:
                if row[ci] >= 0.12:
                    local_bible |= chap_wordsets[ci]
            rec = records[start + i]
            kept = [w for w in WORD_RE.findall(rec["text_en"].lower()) if w not in local_bible and w not in base_stop]
            if len(kept) >= 8:
                valid_records.append(rec)
                residual_texts.append(" ".join(kept))

    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_df=0.08, max_features=45000, sublinear_tf=True)
    X_t = normalize(vec.fit_transform(residual_texts), norm="l2")
    X_s = normalize(TruncatedSVD(n_components=256, random_state=42).fit_transform(X_t), norm="l2").astype(np.float32)

    idx_a = np.array([i for i, r in enumerate(valid_records) if r["stratum"] == "A"])
    idx_b = np.array([i for i, r in enumerate(valid_records) if r["stratum"] == "B"])
    idx_c_vic = np.array([i for i, r in enumerate(valid_records) if r["stratum"] == "C" and r["source"] in C_VICTORIAN])
    idx_c_mod = np.array([i for i, r in enumerate(valid_records) if r["stratum"] == "C" and (r["source"] in C_MODERN or r["source"].startswith("Midrash Tanchuma Buber"))])

    def sim_max(ia, ib):
        s = 0.70 * (X_t[ia] @ X_t[ib].T).toarray().astype(np.float32) + 0.30 * (X_s[ia] @ X_s[ib].T)
        return s.max(axis=1)

    # Size-matched comparison: subsample each comparator to N = min(len(idx_b), len(idx_c_vic), len(idx_c_mod))
    rng = np.random.default_rng(42)
    N = min(len(idx_b), len(idx_c_vic), len(idx_c_mod))
    b_sub = rng.choice(idx_b, size=N, replace=False)
    vic_sub = rng.choice(idx_c_vic, size=N, replace=False)
    mod_sub = rng.choice(idx_c_mod, size=N, replace=False)

    m_b = sim_max(idx_a, b_sub)
    m_vic = sim_max(idx_a, vic_sub)
    m_mod = sim_max(idx_a, mod_sub)

    out = {
        "n_stratum_a": int(len(idx_a)),
        "size_matched_n_per_group": int(N),
        "raw_group_sizes": {"B": int(len(idx_b)), "C_victorian_pd": int(len(idx_c_vic)), "C_modern_ai": int(len(idx_c_mod))},
        "mean_max_sim_to_B": round(float(m_b.mean()), 4),
        "mean_max_sim_to_C_victorian_pd": round(float(m_vic.mean()), 4),
        "mean_max_sim_to_C_modern_ai": round(float(m_mod.mean()), 4),
        "frac_A_closer_to_C_victorian_than_B": round(float((m_vic > m_b).mean()), 4),
        "frac_A_closer_to_C_modern_than_B": round(float((m_mod > m_b).mean()), 4),
        "frac_A_closer_to_C_victorian_than_C_modern": round(float((m_vic > m_mod).mean()), 4),
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
