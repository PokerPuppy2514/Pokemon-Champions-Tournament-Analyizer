# PASRS replay router

The router is a local companion service. It receives a saved Pokémon Showdown replay URL, associates it with a selected team, stores it in a local SQLite queue, and can append it to that team's PASRS Google Sheet.

It is not installed into or hosted by Pokémon Showdown. The optional Chrome popup is a small companion add-on that runs on your computer, reads the replay URL from the current tab, and sends it to the local router.

## Start locally

From the repository root, install the router dependency and copy the example configuration:

```powershell
python -m pip install -r pasrs-replay-router/requirements.txt
Copy-Item pasrs-replay-router/config.example.json pasrs-replay-router/config.json
```

Edit `pasrs-replay-router/config.json` with a player name, API token, and one team entry per PASRS workbook. Then start the local server:

```powershell
python pasrs-replay-router/router.py
```

The server listens only on `127.0.0.1:8765`. It keeps accepted replay URLs in `pasrs-replay-router/router.sqlite3`. If a team has no spreadsheet ID configured, the replay stays in the local queue.

## Connect PASRS

PASRS does not expose a documented integration API, and this project has not confirmed the current version's replay input cells. Before enabling Sheets writes:

1. Copy PASRS to your Google Drive.
2. Confirm the tab and A1 range where PASRS expects replay URLs.
3. Add that spreadsheet ID and range to the team's config entry.
4. Create a Google service account, enable the Google Sheets API, and share each PASRS workbook with the service account email as an editor.
5. Save the downloaded service-account JSON as `pasrs-replay-router/service-account.json`.

The config supports `columns` to define what is appended. Its example only appends `replay_url`; set the correct range and columns for your PASRS copy before sending production data. The router does not overwrite existing PASRS formulas.

## Optional Chrome companion

Copy `extension/settings.example.js` to `extension/settings.js`, then load `pasrs-replay-router/extension` as an unpacked extension at `chrome://extensions` with Developer mode enabled. Set the same token in `extension/settings.js` and `config.json`. On a saved Showdown replay page, open the popup, choose the team, and submit. Team selection is explicit so different builds with the same six species do not get mixed up.

To stop the router, press `Ctrl+C` in its terminal. This local-first setup is enough for one computer. Hosting it elsewhere is only useful if other devices need to submit replays; then the endpoint and Google credentials need remote authentication and secure secret storage.
