# Supply Planner Exception Agent (ITP 4410)

Izzie Chimenti and Annie Carter. Production Planner II, Abbott Laboratories. **All data is synthetic.**

The code does all the math (standardize → validate → planning data hub → exception rules + course formulas).
A Custom GPT in ChatGPT Edu explains the results and drafts emails. A human approves every action.

## Run the dashboard
**Online (recommended for the demo):** deploy this repo on Streamlit Community Cloud (share.streamlit.io → New app → this repo → main file `app.py`).

**Locally:** `pip install -r requirements.txt` then `streamlit run app.py`

The dashboard reads `data/incoming/week_XX/` by default. To read the live Google Sheets instead, share the 6 weekly
Sheets as "Anyone with the link: Viewer" and turn on **Read live Google Sheets** in the sidebar.

## Files
- `app.py`: 3-page Streamlit dashboard (overview, SKU detail with decisions, emails and decision log)
- `src/pipeline.py`: the whole pipeline and all formulas (search `COURSE FORMULAS`)
- `Abbott_Supply_Planner_Agent.ipynb`: same pipeline in Google Colab, reading the Google Sheets directly
- `tests/run_eval.py`: 40 automated test cases → `tests/evaluation_set.xlsx`
- `make_data.py`: regenerates the synthetic data
