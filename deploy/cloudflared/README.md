# Cloudflare Tunnel and DNS

The home server opens no inbound ports. `cloudflared` (Compose profile `tunnel`)
dials out to Cloudflare, and Cloudflare forwards `api.chess.dodders.org` down the tunnel
to the `api` service. The frontend (`chess.dodders.org`) is served by Cloudflare Pages.

## One-time setup (Cloudflare dashboard)

1. Zero Trust → Networks → Tunnels → **Create a tunnel** (Cloudflared). Name it `blunderbuss`.
2. Copy the tunnel token into `deploy/.env` as `CLOUDFLARE_TUNNEL_TOKEN`. Never commit it.
3. Add a **public hostname**: `api.chess.dodders.org`, service type `HTTP`, URL `api:8000`.
   Cloudflare creates the proxied `CNAME` for `api` automatically.
4. Pages → the project → Custom domains → add `chess.dodders.org` (creates its `CNAME`).
5. Start it: `docker compose -f deploy/docker-compose.yml --profile tunnel up -d`.

## Check

```
curl -fsS https://api.chess.dodders.org/health
```

`tests/test_compose_no_inbound.py` fails CI if any service publishes a port on a
non-loopback address or if `cloudflared` publishes any port at all.
