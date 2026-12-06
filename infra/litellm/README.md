# LiteLLM proxy for Orbit

Counts every AI call Orbit makes (tokens, estimated cost, latency, failures, and which Orbit feature made it).
Orbit shows the numbers in Settings > AI usage. The full LiteLLM dashboard is at http://localhost:4000/ui.

## Start

    cd infra/litellm
    docker compose up -d

It listens on `127.0.0.1:4000` only and stores its data in a `litellm` database inside the existing
`notifi-postgres` container, which it reaches over the `orbit-net` Docker network. Create the network once with
`docker network create orbit-net` and start `notifi-postgres` on it (the command is in `apps/backend/history_store.py`).
The database port is published on `127.0.0.1` only. `.env` here holds the admin key and database URL. Do not share it.

## Connect Orbit

`apps/backend/.env` needs:

    LITELLM_BASE_URL=http://localhost:4000
    LITELLM_API_KEY=<virtual key named "orbit">        # used for AI calls
    LITELLM_VIEWER_KEY=<read-only viewer key>          # used only to read usage in the pane

Restart Orbit. Remove `LITELLM_BASE_URL` to go back to calling Vertex AI directly.
If the proxy is down, Orbit calls Vertex AI directly for 30 seconds at a time and tries the proxy again after that.

## Keys

Create or rotate keys with the admin key (`LITELLM_MASTER_KEY` in `.env`):

    # key Orbit uses for AI calls, with an optional monthly cap in USD
    curl -s localhost:4000/key/generate -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
      -H 'Content-Type: application/json' -d '{"key_alias":"orbit","max_budget":5,"budget_duration":"1mo"}'

    # read-only key for the usage pane
    curl -s localhost:4000/user/new -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
      -H 'Content-Type: application/json' -d '{"user_id":"orbit-viewer","user_role":"proxy_admin_viewer"}'
    curl -s localhost:4000/key/generate -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
      -H 'Content-Type: application/json' -d '{"user_id":"orbit-viewer","key_alias":"orbit-viewer"}'

When a budget runs out the proxy refuses the call and Orbit's AI features fall back to their basic versions.
Orbit does not bypass the proxy on a budget error.

## Notes

- Prompts, commit messages and audio are not stored (`store_prompts_in_spend_logs: false`).
- Features are tagged `feature:task-parser`, `rescue-plan`, `project-autofill`, `timesheet` and `voice`.
- The Vertex project and region come from `.env` (`GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`). The service account file is mounted by `docker-compose.yml`.
