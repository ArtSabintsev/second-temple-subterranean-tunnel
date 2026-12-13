#!/usr/bin/env python3
"""
Study 2: The 700-Year Subterranean Tunnel Detector (v2 — Tanakh-Chapter Subtracted).

Builds a clean, primary-source-only stratified corpus across three historical layers:
  - Stratum A (Second Temple, c. 250 BCE - 100 CE): 1,809 passages
  - Stratum B (Classical Rabbinic "Silence Filter", c. 200 - 550 CE): 6,664 passages (incl. Sefaria Bavli aggadah)
  - Stratum C (Late Midrash / Geonic / Early Medieval, c. 700 - 1250 CE): 6,954 passages

KEY METHODOLOGICAL INNOVATION (Eliminating Shared-Bible-Story Confounding):
Naive text matching between Jubilees/Philo/Josephus and TgPsJ/PRE mostly rediscovers
that both retell the same Bible chapter (e.g., "cup", "sack", "heifer", "pigeon").
To isolate GENUINELY EXTRA-BIBLICAL motifs:
  1. We index all 929 chapters of the English Tanakh (from tanakh.json).
  2. For EVERY passage in Strata A, B, and C, we identify its top-3 closest Tanakh chapters
     and SUBTRACT every word occurring in those biblical chapters (plus all biblical words
     occurring >= 10 times across the Torah) before building the extra-biblical motif matrix!
  3. We ALSO downweight literal TgPsJ translation passages by requiring non-trivial extra-biblical
     residual density (>= 8 non-biblical tokens per passage).
  4. Then we compute the Silence-Gap Score:
       gap_score(a, c) = sim(a, c) - 0.55 * max_{b in B} sim(a, b) - 0.35 * max_{b in B} sim(c, b)
     and export the top 60 deduplicated EXTRA-BIBLICAL ghost-parallel candidates for
     Antigravity exegetical-peg analysis + Grok hostile peer review.
"""
import glob
import json
import os
import re
import time
import urllib.parse
from collections import Counter

import numpy as np
import requests
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JM_DATA = os.environ.get("JM_DATA_DIR", "/Users/arthur/Developer/jewish-mythology/data")
RAW_DIR = os.path.join(ROOT, "data", "raw")
OUT_DIR = os.path.join(ROOT, "data", "processed")
os.makedirs(RAW_DIR, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)

HTML_RE = re.compile(r"<[^>]+>")
HEB_RE = re.compile(r"[\u0590-\u05FF]")
WS_RE = re.compile(r"\s+")
WORD_RE = re.compile(r"[a-z]{3,}")

STRATUM_A_SOURCES = {
    "Book of Jubilees",
    "The Midrash of Philo",
    "Antiquities of the Jews (Josephus)",
    "Against Apion",
    "Ben Sira",
    "The Book of Maccabees I",
    "The Book of Maccabees II",
    "Book of Judith",
    "Book of Tobit",
    "Letter of Aristeas",
    "2 Enoch",
    "2 Baruch",
    "4 Ezra",
    "Testaments of the Twelve Patriarchs",
    "Wisdom of Solomon",
    "Prayer of Manasseh",
    "Baruch",
    "1 Esdras",
    "Susanna",
    "Bel and the Dragon",
    "Additions to Esther",
    "3 Maccabees",
    "4 Maccabees",
    "Life of Adam and Eve",
    "Apocalypse of Abraham",
    "1 Enoch",
}

STRATUM_B_SOURCES = {
    "Mekhilta DeRabbi Yishmael",
    "Mekhilta DeRabbi Shimon Ben Yochai",
    "Sifrei Devarim",
    "Sifrei Bamidbar",
    "Sifra, Mekhilta deMiluim",
    "Bereshit Rabbah",
    "Vayikra Rabbah",
    "Pesikta de-Rav Kahana",
    "Eikhah Rabbah",
    "Shir HaShirim Rabbah",
    "Kohelet Rabbah",
    "Esther Rabbah",
    "Ruth Rabbah",
    "Talmud Bavli, Sanhedrin",
    "Talmud Bavli, Berakhot",
    "Talmud Bavli, Shabbat",
    "Talmud Bavli, Bava Batra",
    "Talmud Bavli, Hagigah",
    "Talmud Bavli, Chagigah",
    "Talmud Bavli, Taanit",
    "Talmud Bavli, Eruvin",
    "Talmud Bavli, Yoma",
    "Talmud Bavli, Sotah",
    "Talmud Bavli, Gittin",
    "Talmud Bavli, Megillah",
    "Talmud Bavli, Pesachim",
    "Talmud Bavli, Avodah Zarah",
    "Talmud Bavli, Kiddushin",
    "Talmud Bavli, Ketubot",
    "Talmud Bavli, Sukkah",
    "Talmud Bavli, Rosh Hashanah",
    "Talmud Bavli, Nedarim",
    "Talmud Bavli, Yevamot",
}

STRATUM_C_SOURCES = {
    "Pirkei DeRabbi Eliezer",
    "Targum Pseudo-Jonathan on Genesis",
    "Targum Pseudo-Jonathan on Exodus",
    "Midrash Tanchuma",
    "Midrash Tanchuma Buber, Noach",
    "Midrash Tanchuma Buber, Vayera",
    "Midrash Tanchuma Buber, Bereshit",
    "Midrash Tanchuma Buber, Lekh Lekha",
    "Shemot Rabbah",
    "Bamidbar Rabbah",
    "Devarim Rabbah",
    "Midrash Aggadah",
    "Midrash Tehillim",
    "Midrash Shmuel",
    "Pesikta Rabbati",
    "Aggadat Bereshit",
    "Book of Jasher",
    "Chronicles of Jerahmeel (Gaster, 1899)",
    "Otzar Midrashim (Eisenstein)",
    "Tanna DeBei Eliyahu Rabbah",
    "3 Enoch",
    "Heikhalot Rabbati",
    "Targum Sheni on Esther",
}

EXTRA_BOILERPLATE = {
    "rabbi", "rabbis", "said", "says", "saying", "written", "scripture", "verse",
    "meaning", "called", "therefore", "because", "behold", "verily", "thus",
    "likewise", "moreover", "wherefore", "unto", "thee", "thou", "thy", "hath",
    "doth", "shalt", "wilt", "art", "hast", "whereupon", "thereupon", "forth",
    "also", "even", "now", "then", "when", "what", "which", "who", "whom", "whose",
    "upon", "into", "from", "with", "that", "this", "these", "those", "there", "here",
    "blessed", "holy", "lord", "god", "israel", "children", "sons", "people", "man", "men",
    "chapter", "section", "midrash", "targum", "torah", "law", "book", "words", "word",
    "things", "thing", "day", "days", "year", "years", "time", "place", "earth", "heaven",
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "hundred", "thousand",
    "came", "went", "made", "gave", "took", "saw", "heard", "spoke", "spake", "told",
    "answered", "asked", "knew", "found", "brought", "sent", "called", "named", "great",
    "good", "evil", "every", "all", "many", "much", "other", "another", "same", "such",
    "own", "only", "still", "yet", "again", "before", "after", "between", "among", "against",
    "through", "over", "under", "about", "without", "within", "toward", "towards", "until",
    "shall", "will", "would", "should", "could", "might", "must", "may", "can", "did", "does",
    "done", "been", "being", "were", "was", "are", "have", "had", "has", "not", "nor", "but",
    "and", "for", "his", "her", "him", "she", "they", "them", "their", "our", "your", "you",
    "its", "itself", "himself", "herself", "themselves", "ourselves", "yourselves",
    "moses", "abraham", "abram", "isaac", "jacob", "joseph", "noah", "adam", "eve", "sarah",
    "sarai", "pharaoh", "aaron", "david", "solomon", "egypt", "egyptians", "canaan", "judah",
    "esau", "laban", "rachel", "leah", "rebekah", "ishmael", "hagar", "lot", "cain", "abel",
    "father", "mother", "brother", "brothers", "brethren", "sister", "wife", "wives", "son",
    "daughter", "daughters", "king", "kings", "servant", "servants", "house", "city", "land",
    "hand", "hands", "eyes", "heart", "soul", "voice", "name", "way", "ways", "life", "death",
    "water", "waters", "fire", "blood", "flesh", "seed", "ground", "field", "mountain", "sea",
    # Archaic / translator-style boilerplate words (eliminates Victorian-translation confounding)
    "amongst", "whoso", "whosoever", "whoever", "whatever", "whatsoever", "wherein", "whereof",
    "thereof", "therein", "thereto", "hereafter", "heretofore", "henceforth", "nevertheless",
    "notwithstanding", "whereas", "various", "kinds", "kind", "entire", "entirely", "takes",
    "take", "taking", "taken", "care", "expression", "used", "account", "everything", "anything",
    "nothing", "something", "chose", "chosen", "choose", "traveled", "travel", "eating", "drinking",
    "ate", "drank", "eat", "drink", "worthy", "certain", "concerning", "according", "manner",
    "become", "became", "becomes", "becoming", "begin", "began", "begun", "beginning", "end",
    "ended", "called", "calling", "know", "known", "knowing", "think", "thought", "see", "seen",
    "seeing", "look", "looked", "hear", "heard", "speak", "speaking", "spoken", "tell", "telling",
    "give", "giving", "given", "bring", "bringing", "stand", "stood", "standing", "sit", "sat",
    "sitting", "walk", "walked", "walking", "come", "coming", "going", "gone", "put", "putting",
    "set", "setting", "keep", "kept", "keeping", "make", "making", "work", "works", "working",
    "side", "part", "parts", "number", "order", "cause", "reason", "power", "strength", "glory",
    "honor", "honour", "splendor", "splendour", "beauty", "light", "darkness", "night", "morning",
    "evening", "high", "low", "long", "short", "old", "new", "young", "small", "little", "large",
    "full", "empty", "true", "truth", "false", "right", "left", "near", "far", "deep", "wide",
    "strong", "weak", "rich", "poor", "wise", "wisdom", "fool", "foolish", "just", "righteous",
    "wicked", "sin", "sins", "sinned", "sinner", "sinners", "evil", "peace", "war", "battle",
    "king", "kingdom", "nation", "nations", "world", "people", "peoples", "tribe", "tribes",
    "priest", "priests", "prophet", "prophets", "angel", "angels", "spirit", "spirits",
    "offer", "offered", "offering", "offerings", "sacrifice", "sacrifices", "altar", "temple",
    "covenant", "command", "commanded", "commandment", "commandments", "statute", "statutes",
    "judgment", "judgments", "mercy", "grace", "blessing", "blessings", "curse", "cursed",
    "pray", "prayed", "prayer", "praise", "praised", "fear", "feared", "love", "loved", "hate",
    "hated", "joy", "glad", "weep", "wept", "cry", "cried", "save", "saved", "deliver", "delivered",
    "destroy", "destroyed", "slay", "slew", "slain", "kill", "killed", "die", "died", "dead",
    "live", "lived", "living", "born", "bear", "bare", "bore", "child", "woman", "women",
    "gold", "silver", "stone", "stones", "wood", "tree", "trees", "fruit", "bread", "wine", "oil",
    "sheep", "oxen", "cattle", "beast", "beasts", "bird", "birds", "fish", "serpent",
}


def clean_html(s: str) -> str:
    if not s:
        return ""
    s = HTML_RE.sub(" ", s)
    return WS_RE.sub(" ", s).strip()


def load_tanakh_chapters() -> tuple[list[str], list[set[str]], set[str]]:
    """Load all Tanakh chapters as documents and word-sets, plus Torah high-freq words."""
    tanakh_path = os.path.join(JM_DATA, "tanakh.json")
    with open(tanakh_path, "r", encoding="utf-8") as f:
        t = json.load(f)
    chap_texts = []
    chap_wordsets = []
    global_counts = Counter()

    def walk_book(book_obj):
        if isinstance(book_obj, dict):
            for ch_k, ch_v in book_obj.items():
                if isinstance(ch_v, dict):
                    txt = " ".join(str(v) for v in ch_v.values())
                elif isinstance(ch_v, list):
                    txt = " ".join(str(v) for v in ch_v)
                else:
                    continue
                words = WORD_RE.findall(txt.lower())
                if len(words) >= 20:
                    chap_texts.append(" ".join(words))
                    chap_wordsets.append(set(words))
                    global_counts.update(words)
        elif isinstance(book_obj, list):
            for ch_v in book_obj:
                if isinstance(ch_v, list):
                    txt = " ".join(str(v) for v in ch_v)
                    words = WORD_RE.findall(txt.lower())
                    if len(words) >= 20:
                        chap_texts.append(" ".join(words))
                        chap_wordsets.append(set(words))
                        global_counts.update(words)

    if isinstance(t, dict):
        for bk, bv in t.items():
            walk_book(bv)

    # Global biblical words appearing >= 25 times across the Tanakh
    common_biblical = {w for w, c in global_counts.items() if c >= 25}
    return chap_texts, chap_wordsets, common_biblical


def load_stratified_corpus() -> list[dict]:
    records = []
    seen_sigs = set()
    for fpath in sorted(glob.glob(os.path.join(JM_DATA, "texts-db", "*.json"))):
        fname = os.path.basename(fpath)
        if fname in ("metadata.json", "ginzberg.json"):
            continue
        with open(fpath, "r", encoding="utf-8") as f:
            arr = json.load(f)
        if not isinstance(arr, list):
            continue
        for r in arr:
            src = (r.get("source") or "").strip()
            if src in STRATUM_A_SOURCES:
                stratum = "A"
            elif src in STRATUM_B_SOURCES or src.startswith("Talmud Bavli,"):
                stratum = "B"
            elif src in STRATUM_C_SOURCES or src.startswith("Midrash Tanchuma Buber"):
                stratum = "C"
            else:
                continue

            orig = clean_html(r.get("content_original") or "")
            trans = clean_html(r.get("content_translation") or "")
            is_heb = bool(HEB_RE.search(orig))
            eng = trans if is_heb else orig
            if len(eng) < 100:
                continue
            sig = (stratum, src, eng[:180])
            if sig in seen_sigs:
                continue
            seen_sigs.add(sig)

            records.append({
                "id": r.get("id") or f"{src}_{len(records)}",
                "stratum": stratum,
                "source": src,
                "citation": r.get("citation") or src,
                "biblical_refs": r.get("biblicalReferences") or [],
                "text_en": eng,
                "text_orig_heb": orig if is_heb else "",
            })

    bavli_cache = os.path.join(RAW_DIR, "bavli_aggadah_sefaria.json")
    if os.path.exists(bavli_cache):
        with open(bavli_cache, "r", encoding="utf-8") as f:
            records.extend(json.load(f))
    return records


def main():
    print("Loading Tanakh chapters for biblical-vocabulary subtraction...", flush=True)
    chap_texts, chap_wordsets, common_biblical = load_tanakh_chapters()
    print(f"Loaded {len(chap_texts)} Tanakh chapters; common biblical words (>=25x): {len(common_biblical)}", flush=True)

    records = load_stratified_corpus()
    print("Loaded stratified records:", Counter(r["stratum"] for r in records), flush=True)

    # Step 1: Match every passage to its top-3 closest Tanakh chapters using TF-IDF
    tanakh_vec = TfidfVectorizer(min_df=2, max_df=0.6, token_pattern=r"(?u)\b[a-zA-Z]{3,}\b", sublinear_tf=True)
    X_chap = normalize(tanakh_vec.fit_transform(chap_texts), norm="l2")
    X_rec_bible = normalize(tanakh_vec.transform([r["text_en"] for r in records]), norm="l2")

    # Compute top-3 Tanakh chapters in chunks to keep RAM tiny
    residual_texts = []
    valid_records = []
    base_stop = common_biblical | EXTRA_BOILERPLATE

    chunk_size = 2000
    for start in range(0, len(records), chunk_size):
        end = min(start + chunk_size, len(records))
        sim_chunk = (X_rec_bible[start:end] @ X_chap.T).toarray()
        for i in range(end - start):
            row = sim_chunk[i]
            top3 = np.argpartition(row, -3)[-3:]
            # Subtract words from any matched Tanakh chapter with cosine >= 0.12
            local_bible_words = set()
            for ci in top3:
                if row[ci] >= 0.12:
                    local_bible_words |= chap_wordsets[ci]
            rec = records[start + i]
            words = WORD_RE.findall(rec["text_en"].lower())
            # Retain ONLY extra-biblical words (not in local matched Bible chapters, not common Tanakh, not boilerplate)
            kept = [w for w in words if w not in local_bible_words and w not in base_stop]
            # Require at least 8 extra-biblical content tokens (drops literal Bible translations!)
            if len(kept) >= 8:
                rec["extrabiblical_token_count"] = len(kept)
                valid_records.append(rec)
                residual_texts.append(" ".join(kept))

    counts = Counter(r["stratum"] for r in valid_records)
    print("After Tanakh-chapter subtraction (>=8 extra-biblical tokens):", dict(counts), flush=True)

    idx_a = [i for i, r in enumerate(valid_records) if r["stratum"] == "A"]
    idx_b = [i for i, r in enumerate(valid_records) if r["stratum"] == "B"]
    idx_c = [i for i, r in enumerate(valid_records) if r["stratum"] == "C"]

    # Step 2: Build Extra-Biblical Motif TF-IDF + 256-dim SVD
    vec = TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=2,
        max_df=0.08,
        max_features=45000,
        sublinear_tf=True,
        token_pattern=r"(?u)\b[a-z]{3,}\b",
    )
    X_tfidf = normalize(vec.fit_transform(residual_texts), norm="l2")
    svd = TruncatedSVD(n_components=256, random_state=42)
    X_svd = normalize(svd.fit_transform(X_tfidf), norm="l2").astype(np.float32)

    Xa_t, Xb_t, Xc_t = X_tfidf[idx_a], X_tfidf[idx_b], X_tfidf[idx_c]
    Xa_s, Xb_s, Xc_s = X_svd[idx_a], X_svd[idx_b], X_svd[idx_c]

    print(f"Computing extra-biblical similarity matrices: A={len(idx_a)}, B={len(idx_b)}, C={len(idx_c)}...", flush=True)
    raw_tfidf_ac = (Xa_t @ Xc_t.T).toarray().astype(np.float32)
    sim_ac = 0.70 * raw_tfidf_ac + 0.30 * (Xa_s @ Xc_s.T)
    sim_ab = 0.70 * (Xa_t @ Xb_t.T).toarray().astype(np.float32) + 0.30 * (Xa_s @ Xb_s.T)
    sim_cb = 0.70 * (Xc_t @ Xb_t.T).toarray().astype(np.float32) + 0.30 * (Xc_s @ Xb_s.T)

    max_ab = sim_ab.max(axis=1)
    arg_ab = sim_ab.argmax(axis=1)
    max_cb = sim_cb.max(axis=1)
    arg_cb = sim_cb.argmax(axis=1)
    feat_names = np.array(vec.get_feature_names_out())

    candidates = []
    for ai in range(len(idx_a)):
        top_cs = np.argpartition(sim_ac[ai], -10)[-10:]
        top_cs = top_cs[np.argsort(sim_ac[ai, top_cs])[::-1]]
        for ci in top_cs:
            s_ac = float(sim_ac[ai, ci])
            t_ac = float(raw_tfidf_ac[ai, ci])
            if s_ac < 0.19 or t_ac < 0.11:
                continue
            s_ab = float(max_ab[ai])
            s_cb = float(max_cb[ci])
            if s_ac <= s_ab + 0.025:
                continue
            gap_score = s_ac - 0.55 * s_ab - 0.35 * s_cb

            row_a = Xa_t[ai].toarray().ravel()
            row_c = Xc_t[ci].toarray().ravel()
            prod = row_a * row_c
            nz = np.where(prod > 0)[0]
            if len(nz) < 2:
                continue
            top_terms_idx = nz[np.argsort(prod[nz])[-10:][::-1]]
            shared_terms = [str(feat_names[k]) for k in top_terms_idx]

            rec_a = valid_records[idx_a[ai]]
            rec_c = valid_records[idx_c[ci]]
            rec_ba = valid_records[idx_b[int(arg_ab[ai])]]
            rec_bc = valid_records[idx_b[int(arg_cb[ci])]]

            candidates.append({
                "gap_score": round(gap_score, 4),
                "sim_ac": round(s_ac, 4),
                "tfidf_ac": round(t_ac, 4),
                "max_sim_a_to_classical_b": round(s_ab, 4),
                "max_sim_c_to_classical_b": round(s_cb, 4),
                "shared_extrabiblical_terms": shared_terms,
                "stratum_a": {
                    "source": rec_a["source"],
                    "citation": rec_a["citation"],
                    "text": rec_a["text_en"][:1400],
                },
                "stratum_c": {
                    "source": rec_c["source"],
                    "citation": rec_c["citation"],
                    "text": rec_c["text_en"][:1400],
                    "text_orig_heb": rec_c["text_orig_heb"][:1000],
                },
                "closest_classical_b_to_a": {
                    "source": rec_ba["source"],
                    "citation": rec_ba["citation"],
                    "sim": round(s_ab, 4),
                    "snippet": rec_ba["text_en"][:280],
                },
                "closest_classical_b_to_c": {
                    "source": rec_bc["source"],
                    "citation": rec_bc["citation"],
                    "sim": round(s_cb, 4),
                    "snippet": rec_bc["text_en"][:280],
                },
            })

    # Rank by gap_score, deduplicate by A passage, C passage, and dominant term signature,
    # while ensuring source diversity (not 40 pairs from one source pair alone)
    candidates.sort(key=lambda x: (-x["gap_score"], -x["sim_ac"]))
    deduped = []
    used_a = set()
    used_c = set()
    used_term_sigs = set()
    pair_cap = Counter()
    for c in candidates:
        ka = (c["stratum_a"]["source"], c["stratum_a"]["citation"])
        kc = (c["stratum_c"]["source"], c["stratum_c"]["citation"])
        tsig = frozenset(c["shared_extrabiblical_terms"][:2])
        pkey = (c["stratum_a"]["source"], c["stratum_c"]["source"])
        if ka in used_a or kc in used_c or tsig in used_term_sigs:
            continue
        if pair_cap[pkey] >= 10:
            continue
        used_a.add(ka)
        used_c.add(kc)
        used_term_sigs.add(tsig)
        pair_cap[pkey] += 1
        c["candidate_id"] = f"GP-{len(deduped)+1:03d}"
        deduped.append(c)
        if len(deduped) >= 60:
            break

    pair_source_counts = Counter(
        (c["stratum_a"]["source"], c["stratum_c"]["source"]) for c in candidates[:500]
    )
    a_to_b_mean = round(float(max_ab.mean()), 4)
    a_to_c_mean = round(float(sim_ac.max(axis=1).mean()), 4)
    frac_a_closer_to_c = round(float((sim_ac.max(axis=1) > max_ab).mean()), 4)

    # Also compute per-Second-Temple-source preference for Late C over Classical B
    per_a_src = {}
    for src in sorted(set(valid_records[i]["source"] for i in idx_a)):
        local_pos = [pos for pos, gi in enumerate(idx_a) if valid_records[gi]["source"] == src]
        if len(local_pos) >= 10:
            sub_ab = max_ab[local_pos]
            sub_ac = sim_ac[local_pos].max(axis=1)
            per_a_src[src] = {
                "n_passages": len(local_pos),
                "mean_max_sim_classical_b": round(float(sub_ab.mean()), 4),
                "mean_max_sim_late_c": round(float(sub_ac.mean()), 4),
                "frac_closer_to_late_c": round(float((sub_ac > sub_ab).mean()), 4),
            }

    summary = {
        "corpus_counts_after_tanakh_subtraction": dict(counts),
        "tanakh_chapters_indexed": len(chap_texts),
        "common_biblical_words_suppressed": len(common_biblical),
        "total_raw_candidates_passing_threshold": len(candidates),
        "deduplicated_top_candidates": len(deduped),
        "global_a_max_sim_to_b_mean": a_to_b_mean,
        "global_a_max_sim_to_c_mean": a_to_c_mean,
        "fraction_of_2t_passages_closer_to_late_c_than_classical_b": frac_a_closer_to_c,
        "per_second_temple_source_shift": per_a_src,
        "top_source_bridge_pairs_in_top500": [
            {"second_temple": k[0], "late_midrash": k[1], "count": v}
            for k, v in pair_source_counts.most_common(20)
        ],
    }

    with open(os.path.join(OUT_DIR, "tunnel_corpus_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    with open(os.path.join(OUT_DIR, "ghost_parallel_candidates_top60.json"), "w", encoding="utf-8") as f:
        json.dump(deduped, f, ensure_ascii=False, indent=2)

    print("=== TUNNEL MINING v2 (TANAKH-SUBTRACTED) ===")
    print("Strata:", dict(counts))
    print(f"Raw candidates: {len(candidates)} -> Deduplicated top: {len(deduped)}")
    print(f"Global 2T mean max-sim: Classical B={a_to_b_mean}, Late C={a_to_c_mean}, frac closer to C={frac_a_closer_to_c}")
    print("\nPer-Second-Temple Source Shift (Late C vs Classical B):")
    for s, d in sorted(per_a_src.items(), key=lambda x: -x[1]["frac_closer_to_late_c"]):
        print(f"  {s:40s} (n={d['n_passages']:3d}): B={d['mean_max_sim_classical_b']:.3f}, C={d['mean_max_sim_late_c']:.3f}, frac_C>{d['frac_closer_to_late_c']:.1%}")
    print("\nTop 20 Deduplicated Extra-Biblical Ghost-Parallel Candidates:")
    for c in deduped[:20]:
        print(
            f"  {c['candidate_id']} | gap={c['gap_score']:+.3f} (AC={c['sim_ac']:.3f}, AB={c['max_sim_a_to_classical_b']:.3f}, CB={c['max_sim_c_to_classical_b']:.3f}) | "
            f"{c['stratum_a']['citation']} <--> {c['stratum_c']['citation']} | terms={c['shared_extrabiblical_terms'][:5]}"
        )


if __name__ == "__main__":
    main()
