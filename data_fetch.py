name: Daily market dashboard

on:
  schedule:
    # Runs at 21:30 UTC = 4:30pm ET (after US market close at 4:00pm ET)
    # Adjust if you're in a different timezone or want a different time.
    - cron: "30 21 * * 1-5"
  workflow_dispatch: {}   # allows manual "Run workflow" button for testing

permissions:
  contents: write   # needed to commit the JSON output back to the repo

jobs:
  run-dashboard:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repo
        uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Install dependencies
        run: pip install -r requirements.txt

      - name: Run dashboard pipeline
        run: python main.py

      - name: Send email report
        env:
          SMTP_HOST: ${{ secrets.SMTP_HOST }}
          SMTP_PORT: ${{ secrets.SMTP_PORT }}
          SMTP_USER: ${{ secrets.SMTP_USER }}
          SMTP_PASSWORD: ${{ secrets.SMTP_PASSWORD }}
          REPORT_TO: ${{ secrets.REPORT_TO }}
        run: python send_email.py

      - name: Commit updated data
        run: |
          git config user.name "dashboard-bot"
          git config user.email "actions@github.com"
          git add output/dashboard_data.json
          git diff --quiet --cached || git commit -m "Update dashboard data: $(date -u +%Y-%m-%d)"
          git push
