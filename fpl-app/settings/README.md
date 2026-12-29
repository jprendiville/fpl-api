# Admin actions

Run `python manage.py migrate` from `fpl-app`, then open **Settings → Admin actions**
in fpl-web. Anyone who can reach the endpoint can start a refresh or rebuild
without signing in. Keep it on a trusted network.

## API

Use `/api/v1/settings/admin-actions/` for both methods.
POST accepts a JSON body such as `{"action":"refresh-players"}`.

| Action | Scope |
| --- | --- |
| `refresh-all` | Force the full FPL loader, including players and fixtures |
| `refresh-players` | Force the player and history loader |
| `rebuild-current` | Recalculate predictions for the event marked current |
| `rebuild-all` | Recalculate completed and current gameweeks in order |

A successful submission returns 202. A conflicting submission returns 409 and the
existing run. Invalid actions return 400. GET returns 204 before the first run,
otherwise 200 with the latest run. Example response:

```json
{
  "id": 8, "action": "rebuild-all", "status": "partial",
  "message": "Missing prediction data. Refresh FPL data and retry.",
  "details": ["GW2 skipped"],
  "started": "2026-12-29T18:00:00Z", "updated": "2026-12-29T18:03:00Z"
}
```

Poll while the status is `running`. Terminal states are `success`, `partial` and
`failed`. Details list affected teams or skipped weeks. Refreshes and rebuilds can
commit individual updates before an error. Check the API logs before retrying.

A worker thread runs inside the API process. Closing the page is safe. Restarting
the API can interrupt the work. A run without updates for two hours is treated as
timed out and can be retried. Check that the old worker has stopped before retrying.
