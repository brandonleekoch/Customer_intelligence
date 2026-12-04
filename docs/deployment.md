# Optional Streamlit Community Cloud deployment

The owner may publish the **aggregate demo** from the public GitHub repository after review. The repository is already public. Public deployment, a hosted URL, and provider build behavior have yet to be verified. Check the provider's current free-tier terms, supported Python versions, resource limits and inactivity policy before proceeding. [Streamlit deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app) · [Dependency lookup](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)

## Configuration

| Setting | Value |
|---|---|
| Repository and branch | `brandonleekoch/Customer_intelligence`, `main` after approval |
| Entry point | `dashboard/app.py` |
| Python | 3.12 |
| Dependencies | [Dashboard requirements](../dashboard/requirements.txt), placed beside the entry point so Community Cloud finds them before the repository-root lockfile |
| Data | Tracked aggregate CSV and JSON. With no generated dataset in the checkout, the application selects demo mode automatically. |
| Environment | No required environment variables, secrets, keys, external database or cloud credentials. Use `CI_DASHBOARD_MODE=demo` on hosts that support environment variables if an explicit override is desired. |

Community Cloud runs the application with the repository root as the working directory. The `.` requirement installs the local Python package from that directory. The wheel dependencies are pinned from `uv.lock` and exclude the optional model training and notebook stacks. The demo retains seven pages, calculators and aggregate downloads. Individual customer lookup, local contributions and customer-level chart samples need full local mode.

From the repository root, reproduce the deployment dependency set in a disposable local environment:

```bash
uv venv --python 3.12 /tmp/ci-hosting-env
uv pip install --python /tmp/ci-hosting-env/bin/python -r dashboard/requirements.txt
CI_DASHBOARD_MODE=demo /tmp/ci-hosting-env/bin/streamlit run dashboard/app.py --server.address 127.0.0.1
```

When the dashboard extra changes, regenerate the file from the lock:

```bash
{
  printf '# Generated from uv.lock. See docs/deployment.md for the update command.\n'
  uv export --locked --no-dev --extra dashboard --no-emit-project --no-hashes --no-annotate --no-header
  printf '\n# Install the local package from the repository root.\n.\n'
} > dashboard/requirements.txt
```

## Owner publication steps

1. Review and merge the portfolio PR. Decide how you want to license the repository before inviting reuse.
2. In your Streamlit Community Cloud account, start the deployment flow for the existing GitHub repository. Review the provider's permissions prompts.
3. Select the repository, reviewed branch, entry point and Python 3.12. Leave secrets empty.
4. Confirm the selected plan is free and start deployment. Confirm the app opens in Portfolio demo, navigate all seven pages and test the power and scenario calculators.
5. Share the public URL after reviewing the deployed app. Free-tier suitability and availability depend on the provider's current policies and limits.
