"""
OTCR <> Carevion Policy Simulator — DEMO BUILD

Pre-loaded with cached results from a real run of the production pipeline.
No LLM calls, no OCR, no database. Pick a cached policy / PA form / comparison
from the dropdowns on each page to walk through the product end-to-end.

Source data lives under ./data/ (policies.json, pa_forms.json, comparisons.json,
plus the original policy_pdfs/ and pa_pdfs/ for the OCR document view).
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

DATA_DIR = Path(__file__).parent / "data"
POLICY_PDF_DIR = DATA_DIR / "policy_pdfs"
PA_PDF_DIR = DATA_DIR / "pa_pdfs"

st.set_page_config(page_title="Policy Simulator — Demo", layout="wide")


# ─────────────────────────────────────────────────────────────────────────────
# Cached data loaders
# ─────────────────────────────────────────────────────────────────────────────

@st.cache_data
def load_policies() -> list[dict]:
    return json.loads((DATA_DIR / "policies.json").read_text())


@st.cache_data
def load_pa_forms() -> list[dict]:
    rows = json.loads((DATA_DIR / "pa_forms.json").read_text())
    for r in rows:
        if isinstance(r.get("form_data"), str):
            try:
                r["form_data"] = json.loads(r["form_data"])
            except Exception:
                r["form_data"] = {}
    return rows


@st.cache_data
def load_comparisons() -> list[dict]:
    return json.loads((DATA_DIR / "comparisons.json").read_text())


@st.cache_data
def list_policy_pdfs() -> list[Path]:
    if not POLICY_PDF_DIR.exists():
        return []
    return sorted(POLICY_PDF_DIR.glob("*.pdf"))


@st.cache_data
def list_pa_pdfs() -> list[Path]:
    if not PA_PDF_DIR.exists():
        return []
    return sorted(PA_PDF_DIR.glob("*.pdf"))


@st.cache_data
def render_pdf_pages(pdf_path_str: str, dpi: int = 110) -> list[bytes]:
    """Render PDF pages to PNG bytes — cached so re-render is instant."""
    try:
        from pdf2image import convert_from_path
    except ImportError:
        return []
    try:
        images = convert_from_path(pdf_path_str, dpi=dpi)
    except Exception:
        return []
    out = []
    import io
    for img in images:
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        out.append(buf.getvalue())
    return out


# ─────────────────────────────────────────────────────────────────────────────
# UI Helpers (mirrored from production app)
# ─────────────────────────────────────────────────────────────────────────────

def safe_parse_json(val):
    if isinstance(val, dict):
        return val
    if isinstance(val, str):
        try:
            parsed = json.loads(val)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {}


def policy_label(p: dict) -> str:
    parts = [p.get("policy_title", "Untitled")]
    if p.get("policy_number"):
        parts.append(p["policy_number"])
    if p.get("variant"):
        parts.append(p["variant"])
    ts = p.get("update_at") or p.get("create_at")
    if ts:
        parts.append(str(ts)[:10])
    return " — ".join(parts)


def pa_label(p: dict) -> str:
    fd = p.get("form_data") or {}
    name = (
        fd.get("patient", {}).get("name") if isinstance(fd.get("patient"), dict) else None
    ) or fd.get("member_name") or fd.get("name") or "Unknown"
    proc = p.get("procedure_code") or fd.get("procedure_code") or ""
    mid = p.get("member_id") or fd.get("member_id") or "Unknown"
    return f"{mid} — {name}" + (f" ({proc})" if proc else "")


def decision_badge(d: str) -> str:
    return {"APPROVE": "✅ APPROVED", "DENY": "❌ DENIED", "PEND": "⏳ PENDING"}.get(
        str(d).upper(), str(d).upper()
    )


def color_status(val):
    colors = {
        "MEETS": "background-color:#d4edda;color:#155724",
        "FAILS": "background-color:#f8d7da;color:#721c24",
        "MISSING": "background-color:#fff3cd;color:#856404",
    }
    return colors.get(str(val).upper(), "")


def parse_pipe_table(raw: str) -> pd.DataFrame:
    if not raw:
        return pd.DataFrame()
    lines = [
        l.strip()
        for l in raw.strip().splitlines()
        if "|" in l and not re.match(r"^[\|\-\s]+$", l)
    ]
    if not lines:
        return pd.DataFrame()
    rows = [[c.strip() for c in line.split("|")] for line in lines]
    rows = [
        [c for c in row if c != ""] if row[0] == "" or row[-1] == "" else row
        for row in rows
    ]
    header, data = rows[0], rows[1:]
    width = len(header)
    data = [r + [""] * (width - len(r)) if len(r) < width else r[:width] for r in data]
    return pd.DataFrame(data, columns=header)


def split_decision_reason(combined: str) -> tuple[str, str]:
    """Comparisons table stores 'DENY: reason text' as a single column."""
    if not combined:
        return "", ""
    if ":" in combined:
        head, _, tail = combined.partition(":")
        return head.strip(), tail.strip()
    return combined.strip(), ""


def fuzzy_find_pdf(file_name: str, dir_path: Path) -> Path | None:
    """Match a stored file_name back to its PDF on disk (best-effort)."""
    if not file_name or not dir_path.exists():
        return None
    direct = dir_path / file_name
    if direct.exists():
        return direct
    stem = Path(file_name).stem.lower()
    for p in dir_path.glob("*.pdf"):
        if p.stem.lower() == stem:
            return p
    norm_target = re.sub(r"[^a-z0-9]+", "", stem)
    for p in dir_path.glob("*.pdf"):
        if re.sub(r"[^a-z0-9]+", "", p.stem.lower()) == norm_target:
            return p
    return None


# ─────────────────────────────────────────────────────────────────────────────
# Section renderers (for extracted policy JSON)
# ─────────────────────────────────────────────────────────────────────────────

def render_extracted_policy_json(extract: dict, key_prefix: str = ""):
    """Render the extracted-policy JSON as friendly cards/tables."""
    if not isinstance(extract, dict) or not extract:
        st.info("No structured data extracted.")
        return

    for section_key, section_val in extract.items():
        title = section_key.replace("_", " ").title()
        with st.expander(f"**{title}**", expanded=True):
            _render_value(section_val, key_prefix=f"{key_prefix}{section_key}")


def _render_value(val: Any, key_prefix: str = ""):
    if isinstance(val, list):
        if not val:
            st.caption("(empty)")
            return
        if all(isinstance(x, dict) for x in val):
            df = pd.DataFrame(val)
            st.dataframe(df, use_container_width=True, hide_index=True)
        elif all(not isinstance(x, (dict, list)) for x in val):
            st.write(", ".join(str(x) for x in val))
        else:
            st.json(val, expanded=False)
    elif isinstance(val, dict):
        if not val:
            st.caption("(empty)")
            return
        nested = any(isinstance(v, (dict, list)) for v in val.values())
        if not nested:
            st.dataframe(
                pd.DataFrame([{"Field": k, "Value": "" if v is None else str(v)} for k, v in val.items()]),
                use_container_width=True,
                hide_index=True,
            )
        else:
            for k, v in val.items():
                st.markdown(f"**{k.replace('_', ' ').title()}**")
                _render_value(v, key_prefix=f"{key_prefix}.{k}")
    else:
        st.write(str(val) if val is not None else "—")


# ─────────────────────────────────────────────────────────────────────────────
# Sidebar
# ─────────────────────────────────────────────────────────────────────────────

if "current_step" not in st.session_state:
    st.session_state.current_step = 1

policies = load_policies()
pa_forms = load_pa_forms()
comparisons = load_comparisons()

with st.sidebar:
    st.header("Policy Simulator")
    st.caption("**DEMO BUILD** — pre-loaded cached results, no live pipeline")
    st.divider()

    step = st.radio(
        "Workflow Steps",
        options=[
            "Step 1: Policy Extraction",
            "Step 2: PA Form Extraction",
            "Step 3: Compare & Analyze",
        ],
        index=st.session_state.current_step - 1,
        label_visibility="collapsed",
    )
    new_step = int(step.split(":")[0].replace("Step ", ""))
    if new_step != st.session_state.current_step:
        st.session_state.current_step = new_step
        st.rerun()

    st.divider()
    st.caption(f"📄 Policies cached: **{len(policies)}**")
    st.caption(f"📋 PA Forms cached: **{len(pa_forms)}**")
    st.caption(f"⚖️ Comparisons cached: **{len(comparisons)}**")
    st.divider()
    st.caption(
        "This demo reads from `./data/*.json` snapshots taken from the production "
        "Postgres database. All extractions, OCR, and Gemini calls have already "
        "been run — pick any cached item to inspect the full result."
    )


# ═════════════════════════════════════════════════════════════════════════════
# STEP 1 — POLICY EXTRACTION (cached)
# ═════════════════════════════════════════════════════════════════════════════

if st.session_state.current_step == 1:
    st.title("Policy Form Extractor")
    st.caption("Extract structured data from medical insurance policy documents.")

    if not policies:
        st.warning("No cached policies found in `data/policies.json`.")
        st.stop()

    labels = [policy_label(p) for p in policies]
    sel = st.selectbox(
        "Choose a cached policy extraction",
        labels,
        help="These were extracted by the production pipeline (LLM OCR + structured-output extractor) and saved to the database.",
    )
    policy = policies[labels.index(sel)]

    extract = safe_parse_json(policy.get("edit_data")) or safe_parse_json(policy.get("extract_data")) or {}
    file_name = policy.get("file_name") or ""

    cols = st.columns(4)
    cols[0].metric("Policy Title", policy.get("policy_title", "—"))
    cols[1].metric("Variant", policy.get("variant", "—"))
    cols[2].metric("Source File", file_name or "—")
    cols[3].metric(
        "Created",
        str(policy.get("create_at", ""))[:10] if policy.get("create_at") else "—",
    )

    pdf_path = fuzzy_find_pdf(file_name, POLICY_PDF_DIR)

    tabs = st.tabs(["📑 Document View (OCR)", "🔍 Policy Extraction", "🧾 Raw JSON"])

    with tabs[0]:
        if pdf_path is None:
            st.info(
                "No source PDF on disk for this cached policy. "
                "(File name was: `" + (file_name or "(unknown)") + "`)"
            )
        else:
            st.caption(f"Source PDF: `{pdf_path.name}`")
            with st.spinner("Rendering PDF pages..."):
                pages = render_pdf_pages(str(pdf_path))
            if not pages:
                st.warning(
                    "Could not render the PDF. `pdf2image` requires the system "
                    "binary `poppler` (`brew install poppler`)."
                )
            else:
                page_idx = st.number_input(
                    "Page",
                    min_value=1,
                    max_value=len(pages),
                    value=1,
                    step=1,
                    key="policy_page_idx",
                )
                st.image(pages[page_idx - 1], use_container_width=True)
                st.caption(f"Page {page_idx} of {len(pages)}")

    with tabs[1]:
        st.markdown(
            "Below is the structured policy data the LLM extracted from the OCR text. "
            "Each section corresponds to a different criterion family the simulator uses "
            "when comparing policies against PA requests."
        )
        st.divider()
        render_extracted_policy_json(extract, key_prefix="pol_extract_")

    with tabs[2]:
        st.code(json.dumps(extract, indent=2), language="json")
        st.download_button(
            "Download JSON",
            data=json.dumps(extract, indent=2),
            file_name=f"{policy.get('policy_title', 'policy')}.json",
            mime="application/json",
        )


# ═════════════════════════════════════════════════════════════════════════════
# STEP 2 — PA FORM EXTRACTION (cached)
# ═════════════════════════════════════════════════════════════════════════════

elif st.session_state.current_step == 2:
    st.title("PA Forms Pipeline")
    st.caption(
        "Vision-LLM extraction of Prior Authorization forms. "
        "Pick a cached PA extraction below."
    )

    if not pa_forms:
        st.warning("No cached PA forms found in `data/pa_forms.json`.")
        st.stop()

    labels = [pa_label(p) for p in pa_forms]
    sel = st.selectbox("Choose a cached PA form extraction", labels)
    pa = pa_forms[labels.index(sel)]
    fd = pa.get("form_data") or {}

    src = fd.get("source_filename") or ""
    pdf_path = fuzzy_find_pdf(src, PA_PDF_DIR)

    cols = st.columns(4)
    cols[0].metric("Member ID", fd.get("member_id", "—"))
    cols[1].metric(
        "Patient", fd.get("member_name") or fd.get("name") or "—"
    )
    cols[2].metric(
        "Procedure / Med",
        fd.get("procedure_code") or fd.get("medication_name") or "—",
    )
    cols[3].metric("Source File", src or "—")

    tabs = st.tabs(["📑 PA Form (PDF)", "🧬 Extracted Fields", "🧾 Raw JSON"])

    with tabs[0]:
        if pdf_path is None:
            st.info(
                "No source PDF on disk for this cached PA form. "
                "(File name was: `" + (src or "(unknown)") + "`)"
            )
        else:
            st.caption(f"Source PDF: `{pdf_path.name}`")
            with st.spinner("Rendering PDF pages..."):
                pages = render_pdf_pages(str(pdf_path))
            if not pages:
                st.warning(
                    "Could not render the PDF. `pdf2image` requires `poppler` "
                    "(`brew install poppler`)."
                )
            else:
                page_idx = st.number_input(
                    "Page",
                    min_value=1,
                    max_value=len(pages),
                    value=1,
                    step=1,
                    key="pa_page_idx",
                )
                st.image(pages[page_idx - 1], use_container_width=True)
                st.caption(f"Page {page_idx} of {len(pages)}")

    with tabs[1]:
        st.markdown(
            "Structured fields the vision LLM pulled out of the PA form. "
            "These are exactly the values the simulator checks against each policy."
        )
        st.divider()
        df = pd.DataFrame(
            [{"Field": k, "Value": "" if v is None else str(v)} for k, v in fd.items()]
        )
        st.dataframe(df, use_container_width=True, hide_index=True)

    with tabs[2]:
        st.code(json.dumps(fd, indent=2, default=str), language="json")
        st.download_button(
            "Download JSON",
            data=json.dumps(fd, indent=2, default=str),
            file_name=f"pa_form_{fd.get('member_id', 'unknown')}.json",
            mime="application/json",
        )


# ═════════════════════════════════════════════════════════════════════════════
# STEP 3 — COMPARE & ANALYZE (cached)
# ═════════════════════════════════════════════════════════════════════════════

elif st.session_state.current_step == 3:
    st.title("Prior Authorization Policy Simulator")
    st.caption(
        "Pre-computed comparisons of PA requests against pairs of policies. "
        "Each entry below is a real Gemini-graded evaluation that has been cached "
        "for replay."
    )

    tab1, tab2 = st.tabs(["⚖️ Compare Policies", "🕓 Comparison History"])

    # ─────────────────────────────────────────────────────────────────────────
    # TAB 1 — Pre-computed comparison browser
    # ─────────────────────────────────────────────────────────────────────────
    with tab1:
        if not comparisons:
            st.warning("No cached comparisons in `data/comparisons.json`.")
        else:
            labels = [
                f"#{i+1} · {c.get('time_stamp','')[:19]} · "
                f"{(c.get('policy_a') or '')[:40]} vs {(c.get('policy_b') or '')[:40]}"
                for i, c in enumerate(comparisons)
            ]
            sel = st.selectbox(
                "Pick a cached comparison to view",
                labels,
                help=(
                    "Each row was produced by sending the PA form + two policies to "
                    "Gemini, which returned per-criterion MEETS/FAILS/MISSING grades, "
                    "an APPROVE/DENY decision, a gap-analysis table, and a summary."
                ),
            )
            comp = comparisons[labels.index(sel)]

            label_a = comp.get("policy_a", "Policy A")
            label_b = comp.get("policy_b", "Policy B")
            dA, rA = split_decision_reason(comp.get("result_a", ""))
            dB, rB = split_decision_reason(comp.get("result_b", ""))

            st.markdown("### Authorization Decisions")
            ca, cb = st.columns(2)
            for col, lbl, dec, reason in [
                (ca, label_a, dA, rA),
                (cb, label_b, dB, rB),
            ]:
                with col:
                    st.markdown(f"**{lbl}**")
                    st.markdown(f"**Decision:** {decision_badge(dec)}")
                    st.write(reason or "—")

            if dA and dB and dA != "ERROR" and dB != "ERROR":
                if dA.upper() == dB.upper():
                    st.success(
                        f"Both policies reached the same outcome: **{dA.upper()}**."
                    )
                else:
                    st.warning(
                        f"Outcome divergence — first policy returned **{dA.upper()}** "
                        f"while second returned **{dB.upper()}**."
                    )

            st.markdown("---")
            st.markdown("### Policy Gap Analysis")
            gap_raw = comp.get("outcome_analysis", "") or ""
            gap_df = parse_pipe_table(gap_raw)
            if not gap_df.empty:
                status_cols = [
                    c for c in gap_df.columns if c.lower().startswith("status")
                ]
                if status_cols:
                    styled = gap_df.style.map(color_status, subset=status_cols)
                    st.dataframe(styled, use_container_width=True, hide_index=True)
                else:
                    st.dataframe(gap_df, use_container_width=True, hide_index=True)
            elif gap_raw:
                st.code(gap_raw)
            else:
                st.info("No gap analysis stored for this comparison.")

            with st.expander("Raw stored comparison record"):
                st.json(comp)

    # ─────────────────────────────────────────────────────────────────────────
    # TAB 2 — All comparisons summary table
    # ─────────────────────────────────────────────────────────────────────────
    with tab2:
        if not comparisons:
            st.info("No comparisons to show.")
        else:
            st.caption(f"{len(comparisons)} cached comparison(s).")
            summary_rows = []
            for i, c in enumerate(comparisons, 1):
                dA, rA = split_decision_reason(c.get("result_a", ""))
                dB, rB = split_decision_reason(c.get("result_b", ""))
                summary_rows.append(
                    {
                        "#": i,
                        "Time": str(c.get("time_stamp", ""))[:19],
                        "Policy A": (c.get("policy_a") or "")[:60],
                        "Decision A": dA,
                        "Policy B": (c.get("policy_b") or "")[:60],
                        "Decision B": dB,
                        "Same?": "✅" if dA.upper() == dB.upper() else "⚠️",
                    }
                )
            st.dataframe(
                pd.DataFrame(summary_rows),
                use_container_width=True,
                hide_index=True,
            )

            for i, c in enumerate(reversed(comparisons), 1):
                idx = len(comparisons) - i + 1
                dA, rA = split_decision_reason(c.get("result_a", ""))
                dB, rB = split_decision_reason(c.get("result_b", ""))
                same = "Same outcome" if dA.upper() == dB.upper() else "Divergent outcomes"
                with st.expander(
                    f"#{idx} · {str(c.get('time_stamp',''))[:19]} · {same}",
                    expanded=False,
                ):
                    d1, d2 = st.columns(2)
                    for col, lbl, dec, reason in [
                        (d1, c.get("policy_a"), dA, rA),
                        (d2, c.get("policy_b"), dB, rB),
                    ]:
                        with col:
                            st.markdown(f"**{lbl}**")
                            st.markdown(f"**Decision:** {decision_badge(dec)}")
                            st.caption(reason)

                    st.markdown("**Policy Gap Analysis**")
                    gdf = parse_pipe_table(c.get("outcome_analysis", "") or "")
                    if not gdf.empty:
                        status_cols = [x for x in gdf.columns if x.lower().startswith("status")]
                        if status_cols:
                            st.dataframe(
                                gdf.style.map(color_status, subset=status_cols),
                                use_container_width=True,
                                hide_index=True,
                            )
                        else:
                            st.dataframe(gdf, use_container_width=True, hide_index=True)
                    else:
                        st.write(c.get("outcome_analysis", ""))
