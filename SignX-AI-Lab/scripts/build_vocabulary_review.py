"""Build human-reviewable vocabulary workbook and sufficiency summary (read-only on existing data)."""

import argparse
import json
import logging
import re
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
import pandas as pd

from config import PROCESSED_DIR


LOGGER = logging.getLogger("signx.build_vocabulary_review")

REVIEW_COLUMNS = [
    "Original OCR candidate label",
    "Normalized candidate label",
    "Number of occurrences",
    "Number of distinct source videos",
    "Total usable landmark sequences",
    "Annotation category",
    "Current verification status",
    "Suggested review action",
    "Final manually verified label",
]

AUX_COLUMNS = [
    "Variant Review Group",
    "Variant Cluster Size",
    "Usable Sequences (Normalized Class)",
    "Source Videos",
    "Single-Video Only",
    "No Usable Landmarks",
    "Instructional or Non-Sign",
    "In class_mapping.json",
]


def _norm_label(text: Any) -> str:
    if pd.isna(text):
        return ""
    return " ".join(str(text).strip().lower().split())


def _ocr_canonical_skeleton(text: str) -> str:
    """Create a comparison key strictly for suggesting review clusters (never auto-merged)."""
    s = text.lower().strip()
    s = re.sub(r"\bsigh\b", "sign", s)
    s = re.sub(r"\btoh\b", "to", s)
    s = re.sub(r"\busefull\b", "useful", s)
    s = s.replace("0", "o")
    s = re.sub(r"[^a-z0-9]", "", s)
    return s


def _should_cluster_for_review(norm_a: str, norm_b: str) -> bool:
    if norm_a == norm_b:
        return True
    if len(norm_a) <= 1 or len(norm_b) <= 1:
        return False

    # Do not cluster labels that differ solely by an intentional 1-char letter/digit token
    # (e.g., "let's make d" vs "let's make e", "qmajaaq u for" vs "qmajaaq v for")
    toks_a = norm_a.split()
    toks_b = norm_b.split()
    if len(toks_a) == len(toks_b):
        diffs = [(ta, tb) for ta, tb in zip(toks_a, toks_b) if ta != tb]
        if len(diffs) == 1 and len(diffs[0][0]) == 1 and len(diffs[0][1]) == 1:
            return False

    sk_a = _ocr_canonical_skeleton(norm_a)
    sk_b = _ocr_canonical_skeleton(norm_b)
    if not sk_a or not sk_b:
        return False
    if sk_a == sk_b:
        return True

    # Avoid clustering short tokens (e.g., "for" vs "efor") or distinct days ("monday" vs "sunday")
    if min(len(sk_a), len(sk_b)) < 5:
        return False
    if sk_a[0] != sk_b[0] and len(sk_a) < 8:
        return False

    ratio = SequenceMatcher(None, sk_a, sk_b).ratio()
    return ratio >= 0.87


def build_variant_clusters(
    unique_norms: list[str],
    norm_counts: dict[str, int],
) -> dict[str, tuple[str, int]]:
    """Group obvious OCR spelling variants into connected components for human review."""
    n = len(unique_norms)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    # Bucket by length for fast exact/near comparison without O(n^2) noise
    for i in range(n):
        for j in range(i + 1, n):
            if abs(len(unique_norms[i]) - len(unique_norms[j])) > 5:
                continue
            if _should_cluster_for_review(unique_norms[i], unique_norms[j]):
                union(i, j)

    groups: dict[int, list[str]] = defaultdict(list)
    for idx, norm in enumerate(unique_norms):
        groups[find(idx)].append(norm)

    mapping: dict[str, tuple[str, int]] = {}
    multi_counter = 0
    for _, members in sorted(groups.items(), key=lambda kv: (-len(kv[1]), min(kv[1]))):
        members_sorted = sorted(members)
        if len(members_sorted) > 1:
            multi_counter += 1
            anchor = max(
                members_sorted,
                key=lambda s: (norm_counts.get(s, 0), len(re.sub(r"[^a-z]", "", s)), -len(s)),
            )
            gid = f"VG_{multi_counter:03d} ({anchor})"
        else:
            gid = ""
        for m in members_sorted:
            mapping[m] = (gid, len(members_sorted))
    return mapping


def _choose_primary_category(cats: list[str]) -> str:
    counts: dict[str, int] = defaultdict(int)
    for c in cats:
        counts[str(c)] += 1
    if len(counts) == 1:
        return next(iter(counts))
    # Prefer non-uncertain category if tied, else highest count
    return max(counts.items(), key=lambda kv: (kv[1], kv[0] != "uncertain"))[0]


def _choose_verification_status(statuses: list[str]) -> str:
    uniq = sorted(set(str(s) for s in statuses))
    return uniq[0] if len(uniq) == 1 else "; ".join(uniq)


def _suggest_action(
    cat: str,
    n_videos: int,
    usable_exact: int,
    usable_norm: int,
    cluster_size: int,
    cluster_id: str,
    ver_status: str,
    norm_label: str,
) -> str:
    actions: list[str] = []
    if cat in {"explanatory_instruction", "introductory_sentence", "demonstration_note"}:
        actions.append(f"Exclude from sign vocabulary ({cat})")
    elif cat == "multi_sign_phrase":
        actions.append("Verify phrase segmentation & individual sign boundaries")
    elif cat == "uncertain":
        actions.append("Inspect video frame: confirm real sign vs OCR noise/watermark/t-shirt")
    else:
        if len(norm_label) <= 2 or norm_label in {"for", "is", "how", "my", "to"}:
            actions.append("Check whether connector/fragment or true standalone sign")
        else:
            actions.append("Verify sign meaning & frame boundaries")

    if cluster_size > 1:
        actions.append(f"Review OCR variants in {cluster_id} (do not auto-merge without check)")
    if usable_exact == 0 and usable_norm == 0:
        actions.append("NO usable hand landmarks (0 sequences)")
    if n_videos == 1:
        actions.append("Single-video only (insufficient independent examples)")
    elif n_videos >= 2 and usable_norm > 0:
        actions.append(f"Appears in {n_videos} videos (candidate for multi-video evaluation after verification)")
    if ver_status != "needs_review":
        actions.append(f"Manual status={ver_status}")
    return " | ".join(actions)


def _style_workbook(xlsx_path: Path) -> None:
    wb = openpyxl.load_workbook(xlsx_path)

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    red_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
    yellow_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
    gray_fill = PatternFill(start_color="EDEDED", end_color="EDEDED", fill_type="solid")
    green_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        ws.freeze_panes = "A2"
        if ws.max_row >= 1 and ws.max_column >= 1:
            ws.auto_filter.ref = f"A1:{get_column_letter(ws.max_column)}{ws.max_row}"

        headers = {ws.cell(1, c).value: c for c in range(1, ws.max_column + 1)}
        for c in range(1, ws.max_column + 1):
            cell = ws.cell(1, c)
            cell.fill = header_fill
            cell.font = header_font

        # Auto-fit column widths reasonably
        for c in range(1, ws.max_column + 1):
            max_len = 10
            for r in range(1, min(ws.max_row, 250) + 1):
                val = ws.cell(r, c).value
                if val is not None:
                    max_len = max(max_len, len(str(val)))
            ws.column_dimensions[get_column_letter(c)].width = min(max_len + 3, 52)

        # Conditional row highlighting on review sheets
        if "No Usable Landmarks" in headers and "Instructional or Non-Sign" in headers:
            col_no_lm = headers["No Usable Landmarks"]
            col_instr = headers["Instructional or Non-Sign"]
            col_vids = headers.get("Number of distinct source videos")
            col_single = headers.get("Single-Video Only")
            for r in range(2, ws.max_row + 1):
                is_instr = bool(ws.cell(r, col_instr).value)
                no_lm = bool(ws.cell(r, col_no_lm).value)
                is_single = bool(ws.cell(r, col_single).value) if col_single else False
                n_vids = int(ws.cell(r, col_vids).value or 0) if col_vids else 0

                fill = None
                if is_instr:
                    fill = gray_fill
                elif no_lm:
                    fill = red_fill
                elif n_vids >= 2:
                    fill = green_fill
                elif is_single:
                    fill = yellow_fill

                if fill is not None:
                    for c in range(1, ws.max_column + 1):
                        ws.cell(r, c).fill = fill

    wb.save(xlsx_path)


def build_vocabulary_review(
    validated_xlsx: Path = PROCESSED_DIR / "validated_annotations.xlsx",
    class_mapping_json: Path = PROCESSED_DIR / "metadata" / "class_mapping.json",
    split_manifest_csv: Path = PROCESSED_DIR / "metadata" / "split_manifest.csv",
    output_xlsx: Path = PROCESSED_DIR / "sign_vocabulary_review.xlsx",
    output_md: Path = PROCESSED_DIR / "vocabulary_review_summary.md",
) -> pd.DataFrame:
    """Create sign_vocabulary_review.xlsx and sufficiency summary without mutating inputs."""
    val_df = pd.read_excel(validated_xlsx)
    class_map = json.loads(class_mapping_json.read_text(encoding="utf-8"))
    manifest_df = pd.read_csv(split_manifest_csv)
    base_manifest = manifest_df[manifest_df["is_augmented"] == False].copy()  # noqa: E712

    val_df["orig_label"] = val_df["Candidate Label"].astype(str).str.strip()
    val_df["norm_label"] = val_df["orig_label"].apply(_norm_label)

    # Counts from unaugmented split_manifest
    usable_by_orig = base_manifest.groupby("raw_candidate_label")["sample_id"].count().to_dict()
    usable_by_norm = base_manifest.groupby("normalized_label")["sample_id"].count().to_dict()
    usable_vids_by_norm = base_manifest.groupby("normalized_label")["video_id"].nunique().to_dict()

    unique_norms = sorted(val_df["norm_label"].unique().tolist())
    norm_counts = val_df["norm_label"].value_counts().to_dict()
    variant_clusters = build_variant_clusters(unique_norms, norm_counts)
    cmap_labels = set(class_map["label_to_index"].keys())

    rows: list[dict[str, Any]] = []
    for orig_label, grp in val_df.groupby("orig_label", sort=True):
        norm_lbl = _norm_label(orig_label)
        n_occ = int(len(grp))
        vids = sorted(grp["Video ID"].astype(str).unique().tolist())
        n_vids = len(vids)
        usable_exact = int(usable_by_orig.get(orig_label, 0))
        usable_norm = int(usable_by_norm.get(norm_lbl, 0))
        cat = _choose_primary_category(grp["Caption Category"].tolist())
        ver_status = _choose_verification_status(grp["Review Status"].tolist())
        cluster_id, cluster_sz = variant_clusters.get(norm_lbl, ("", 1))
        is_instr = cat in {"explanatory_instruction", "introductory_sentence", "demonstration_note"}

        action = _suggest_action(
            cat=cat,
            n_videos=n_vids,
            usable_exact=usable_exact,
            usable_norm=usable_norm,
            cluster_size=cluster_sz,
            cluster_id=cluster_id,
            ver_status=ver_status,
            norm_label=norm_lbl,
        )

        rows.append(
            {
                "Original OCR candidate label": orig_label,
                "Normalized candidate label": norm_lbl,
                "Number of occurrences": n_occ,
                "Number of distinct source videos": n_vids,
                "Total usable landmark sequences": usable_exact,
                "Annotation category": cat,
                "Current verification status": ver_status,
                "Suggested review action": action,
                "Final manually verified label": "",
                "Variant Review Group": cluster_id,
                "Variant Cluster Size": cluster_sz,
                "Usable Sequences (Normalized Class)": usable_norm,
                "Source Videos": ", ".join(vids),
                "Single-Video Only": n_vids == 1,
                "No Usable Landmarks": usable_exact == 0,
                "Instructional or Non-Sign": is_instr,
                "In class_mapping.json": norm_lbl in cmap_labels,
            }
        )

    all_cols = REVIEW_COLUMNS + AUX_COLUMNS
    review_df = pd.DataFrame(rows, columns=all_cols)
    review_df = review_df.sort_values(
        [
            "Annotation category",
            "Variant Cluster Size",
            "Variant Review Group",
            "Number of distinct source videos",
            "Total usable landmark sequences",
            "Normalized candidate label",
        ],
        ascending=[True, False, True, False, False, True],
    ).reset_index(drop=True)

    indiv_df = review_df[review_df["Annotation category"] == "individual_sign"].sort_values(
        ["Number of distinct source videos", "Total usable landmark sequences", "Normalized candidate label"],
        ascending=[False, False, True],
    )
    phrase_df = review_df[review_df["Annotation category"] == "multi_sign_phrase"].sort_values(
        ["Number of distinct source videos", "Total usable landmark sequences", "Normalized candidate label"],
        ascending=[False, False, True],
    )
    instr_df = review_df[review_df["Instructional or Non-Sign"] == True].sort_values(  # noqa: E712
        ["Annotation category", "Number of occurrences"], ascending=[True, False]
    )
    variants_df = review_df[review_df["Variant Cluster Size"] > 1].sort_values(
        ["Variant Review Group", "Number of occurrences"], ascending=[True, False]
    )

    # Sufficiency table at normalized-class level (based on usable sequences)
    norm_suff_rows: list[dict[str, Any]] = []
    for norm_lbl, grp in review_df.groupby("Normalized candidate label"):
        all_vids = sorted(
            set(v.strip() for s in grp["Source Videos"] for v in s.split(",") if v.strip())
        )
        usable_cnt = int(usable_by_norm.get(norm_lbl, 0))
        usable_vid_cnt = int(usable_vids_by_norm.get(norm_lbl, 0))
        cat = _choose_primary_category(grp["Annotation category"].tolist())
        if usable_vid_cnt >= 2:
            exp_ready = "Candidate (>=2 videos; needs label verification)"
        elif usable_cnt > 0:
            exp_ready = "Insufficient (1 source video only)"
        else:
            exp_ready = "Excluded / 0 usable landmark sequences"
        norm_suff_rows.append(
            {
                "Normalized candidate label": norm_lbl,
                "Original Variants Count": len(grp),
                "Annotation category": cat,
                "Total Occurrences (All Intervals)": int(grp["Number of occurrences"].sum()),
                "Distinct Source Videos (All Intervals)": len(all_vids),
                "Total Usable Landmark Sequences": usable_cnt,
                "Distinct Videos With Usable Sequences": usable_vid_cnt,
                "Source Videos": ", ".join(all_vids),
                "Experiment Sufficiency": exp_ready,
            }
        )
    suff_df = pd.DataFrame(norm_suff_rows).sort_values(
        ["Distinct Videos With Usable Sequences", "Total Usable Landmark Sequences", "Total Occurrences (All Intervals)"],
        ascending=[False, False, False],
    ).reset_index(drop=True)

    with pd.ExcelWriter(output_xlsx, engine="openpyxl") as writer:
        review_df.to_excel(writer, sheet_name="Vocabulary_Review_All", index=False)
        indiv_df.to_excel(writer, sheet_name="Individual_Signs", index=False)
        phrase_df.to_excel(writer, sheet_name="Multi_Sign_Phrases", index=False)
        instr_df.to_excel(writer, sheet_name="Instructional_and_Non_Sign", index=False)
        variants_df.to_excel(writer, sheet_name="OCR_Variant_Clusters", index=False)
        suff_df.to_excel(writer, sheet_name="Experiment_Sufficiency", index=False)

    _style_workbook(output_xlsx)
    _write_summary_md(review_df, suff_df, class_map, output_md)
    LOGGER.info("Saved vocabulary review workbook to %s (%d rows)", output_xlsx, len(review_df))
    return review_df


def _write_summary_md(
    review_df: pd.DataFrame,
    suff_df: pd.DataFrame,
    class_map: dict[str, Any],
    output_md: Path,
) -> None:
    multi_vid_usable = suff_df[suff_df["Distinct Videos With Usable Sequences"] >= 2]
    single_vid_usable = suff_df[
        (suff_df["Distinct Videos With Usable Sequences"] == 1)
        & (suff_df["Total Usable Landmark Sequences"] > 0)
    ]
    no_usable = review_df[review_df["No Usable Landmarks"] == True]  # noqa: E712
    n_clusters = review_df[review_df["Variant Cluster Size"] > 1]["Variant Review Group"].nunique()

    lines = [
        "# Sign X — Dataset Vocabulary Review & Experiment Sufficiency Summary",
        "",
        "## 1. Vocabulary Counts",
        f"- **Unique original OCR candidate labels (`validated_annotations.xlsx`):** `{len(review_df)}`",
        f"- **Unique normalized candidate labels:** `{review_df['Normalized candidate label'].nunique()}`",
        f"- **Normalized classes in `class_mapping.json` (unchanged):** `{class_map['num_classes']}`",
        f"- **OCR variant review clusters (`>= 2` variants grouped for human check, not auto-merged):** `{n_clusters}` clusters (`{int((review_df['Variant Cluster Size'] > 1).sum())}` labels)",
        f"- **Labels appearing in only 1 source video:** `{int(review_df['Single-Video Only'].sum())}` / `{len(review_df)}`",
        f"- **Labels with 0 usable landmark sequences:** `{len(no_usable)}` / `{len(review_df)}`",
        f"- **Category breakdown (unique original labels):** `{review_df['Annotation category'].value_counts().to_dict()}`",
        "",
        "## 2. Labels With >= 2 Independent Source Videos (Usable Landmark Sequences)",
        "",
        f"Out of `{class_map['num_classes']}` classes in `class_mapping.json`, only **`{len(multi_vid_usable)}`** normalized labels have usable landmark sequences across `>= 2` distinct source videos:",
        "",
        "| Normalized Label | Category | Usable Videos | Usable Sequences | Source Videos | Assessment Note |",
        "| :--- | :--- | ---: | ---: | :--- | :--- |",
    ]
    for _, r in multi_vid_usable.iterrows():
        lbl = r["Normalized candidate label"]
        if lbl in {"for", "is", "how", "you"}:
            note = "Verify: likely phrase fragment / connector or pronoun"
        elif lbl in {"0", "2", "5", "a", "t", "u", "y"}:
            note = "Verify: single digit/letter sign (check t-shirt noise vs real sign)"
        elif lbl in {"a-r", "arpita"}:
            note = "Verify: fingerspelling / proper name across 2 videos"
        else:
            note = "Verify: multi-video sign candidate"
        lines.append(
            f"| `{lbl}` | {r['Annotation category']} | {int(r['Distinct Videos With Usable Sequences'])} | "
            f"{int(r['Total Usable Landmark Sequences'])} | {r['Source Videos']} | {note} |"
        )

    lines.extend(
        [
            "",
            "## 3. Single-Video-Only Usable Classes & Experiment Readiness",
            f"- **Single-video-only usable classes (`1` source video):** `{len(single_vid_usable)}` classes (including core tutorial topics like `monday`–`sunday`, `thank you`, `sad`, `shocked`, `q for| queen`).",
            "- **Training & Evaluation Readiness Conclusion:**",
            "  - Under strict source-video grouping (`video_id` split), **this dataset does NOT yet have enough independent video examples per class for reliable multi-class training/evaluation** (only `14` normalized labels appear in `>= 2` videos, and several are OCR fragments/connectors/numbers or single-creator recordings).",
            "  - **Recommended next steps before model training:**",
            "    1. Manually complete `Final manually verified label` in `dataset/processed/sign_vocabulary_review.xlsx` (especially the `OCR_Variant_Clusters` and `Instructional_and_Non_Sign` tabs).",
            "    2. Filter out connector fragments (`for`, `is`), intro fragments (`silent`), and t-shirt noise (`d1`, `2e`).",
            "    3. Collect additional independent recordings/signers per verified sign class so each target class spans multiple videos/signers across train, val, and test.",
        ]
    )
    output_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Sign X vocabulary review workbook.")
    parser.add_argument("--validated-xlsx", type=Path, default=PROCESSED_DIR / "validated_annotations.xlsx")
    parser.add_argument("--class-mapping", type=Path, default=PROCESSED_DIR / "metadata" / "class_mapping.json")
    parser.add_argument("--split-manifest", type=Path, default=PROCESSED_DIR / "metadata" / "split_manifest.csv")
    parser.add_argument("--output-xlsx", type=Path, default=PROCESSED_DIR / "sign_vocabulary_review.xlsx")
    parser.add_argument("--output-md", type=Path, default=PROCESSED_DIR / "vocabulary_review_summary.md")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    build_vocabulary_review(
        validated_xlsx=args.validated_xlsx,
        class_mapping_json=args.class_mapping,
        split_manifest_csv=args.split_manifest,
        output_xlsx=args.output_xlsx,
        output_md=args.output_md,
    )


if __name__ == "__main__":
    main()
