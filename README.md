# Policy Simulator — Demo Build

A read-only walkthrough of the OTCR × Carevion Policy Simulator. Pre-loaded with cached extractions and Gemini-graded comparisons so the full UX can be demoed without running the (slow, expensive) live LLM/OCR pipeline.

> **Demo data only.** All patient names, member IDs, and phone numbers are synthetic test data (`555-` reserved phone numbers, names like "John M. Doe" / "Seven Test"). Source policy PDFs are the public Aetna / Medicare clinical bulletins.

## Pages

1. **Policy Extraction** — pick from cached structured-policy outputs; view source PDF, extracted JSON sections, and raw JSON.
2. **PA Form Extraction** — pick from cached PA-form vision-LLM outputs; view source PDF, extracted fields, raw JSON.
3. **Compare & Analyze** — pick from cached Gemini comparisons; view APPROVE/DENY decisions side-by-side, color-coded gap-analysis table, and a history grid.

## Run locally

```bash
pip install -r requirements.txt
brew install poppler        # PDF page rendering
streamlit run app.py
```

## Deploy on Streamlit Community Cloud

1. Push this repo to GitHub (must be public for the free tier).
2. Go to <https://share.streamlit.io> → **New app**.
3. Pick this repo, branch `main`, main file `app.py` → **Deploy**.

The included `packages.txt` installs `poppler-utils` on the Streamlit Cloud build image so PDF rendering works out of the box.

## Layout

```
.
├── app.py               # 3-page Streamlit demo
├── requirements.txt     # streamlit, pandas, pdf2image, Pillow
├── packages.txt         # apt packages for Streamlit Cloud (poppler)
├── .streamlit/config.toml
└── data/
    ├── policies.json        # cached policy extractions
    ├── pa_forms.json        # cached PA form extractions
    ├── comparisons.json     # cached Gemini comparison runs
    ├── policy_pdfs/         # source policy PDFs
    └── pa_pdfs/             # source PA form PDFs
```
