# TDX ↔ Inventory Converter (Streamlit)

Browser-based version of the TDX ↔ FileMaker Inventory converter, reusing the original Python conversion engine and the user's current `mapping.json`.

## Run locally

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

## Deploy free on Streamlit Community Cloud

1. Create a **private** GitHub repository such as `tdx-inventory-web` and upload the **contents of this folder** to the repository root. Do **not** commit real university reports.
2. In [Streamlit Community Cloud](https://share.streamlit.io), select **Create app → Deploy a public app from GitHub** (or the deployment option available to your account).
3. Choose your repository, branch `main`, and **main file path `app.py`**.
4. Click **Deploy**. You will get a `*.streamlit.app` URL.
5. Test with de-identified/synthetic spreadsheets first.

If your app must be restricted to authorized staff, confirm Streamlit app permissions and your university's data-handling rules **before uploading real reports**. A private GitHub repo does **not** automatically mean a private deployed website.

## Mapping behavior

- The app starts with `mapping.json` stored in the code repository.
- In **Edit mapping**, you can edit your own mapping JSON for the **current Streamlit session**, or upload a personal JSON file.
- You can download the edited `mapping.json` to save it yourself.
- Mappings are **not written back** to the shared repository or server by the app; one visitor cannot change another visitor's mappings.
- They are **not persistent across sessions or devices**. The future per-user persistence feature requires login/accounts and durable storage (database or per-user cloud storage).

## Notes

- Files are temporarily processed in isolated directories and deleted from the filesystem after conversion. The latest output remains in the user's Streamlit session for download.
- The original conversion engine can read `.xlsx`, `.xlsm`, `.csv`, `.tsv`, and `.txt` files.
- The mapping's status, building, ownership, and key-field rules still require business verification before real imports.
