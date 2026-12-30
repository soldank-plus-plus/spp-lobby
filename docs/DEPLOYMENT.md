# Deployment

How to run the lobby on a server. For local development see [README.md](../README.md).

The lobby and PostgreSQL run in Docker from `docker-compose.yml`. The lobby is published only on `127.0.0.1:8000`, so a reverse proxy on the same host, such as nginx, has to make it available from outside:

```mermaid
flowchart LR
    A[Game servers and clients] --> B[nginx on the host]
    B --> C[Lobby in Docker, 127.0.0.1:8000]
    C --> D[PostgreSQL in Docker]
```

## First setup

1. Copy `docker-compose.yml` and `.env.example` to a directory on the server.
2. Create `.env` with a strong database password:
   ```bash
   cp .env.example .env
   chmod 600 .env
   openssl rand -hex 24    # put the result in .env as POSTGRES_PASSWORD
   ```
   Set the password before the first start. Changing it in `.env` later doesn't change it in an existing database.
3. Set up nginx and `TRUSTED_PROXY_IPS` as described in [Reverse proxy](#reverse-proxy).
4. Start the lobby and the database:
   ```bash
   docker compose --profile prod up -d
   ```
5. Check that it works. The answer is `[]` until a server registers:
   ```bash
   curl http://127.0.0.1:8000/servers
   ```

All settings are described in [README.md](../README.md#environment-variables).

## Reverse proxy

The lobby lists a game server under the ip the connection comes from. Behind nginx every connection comes from nginx, so without the setup below all game servers would share its ip:

- Clients would get nginx's address instead of the game server's.
- Servers with the same port would overwrite each other, and at most 10 could be listed.
- Registration throttling would treat them all as one sender.

nginx can pass the real address in the `X-Forwarded-For` header. Anyone can send that header though, so the lobby reads it only when the connection comes from an address in `TRUSTED_PROXY_IPS`.

### 1. Make nginx add the address

```nginx
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
}
```

Check the configuration and reload it:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

Do this before the next step. If the lobby trusts a proxy that doesn't add the address, a client can register a server under any ip.

### 2. Make the lobby trust nginx

Set `TRUSTED_PROXY_IPS` in `.env` to the address the lobby sees nginx under, not to the addresses of game servers:

| Setup | Value |
| --- | --- |
| nginx on the host, lobby in Docker (`docker-compose.yml`) | `172.16.0.0/12` |
| nginx and the lobby on the same host, without Docker | `127.0.0.1` |

In the first case connections come from the gateway of the Docker network. `172.16.0.0/12` covers the networks Docker usually creates. To check the exact address:

```bash
docker inspect -f '{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}' $(docker compose --profile prod ps -q lobby)
```

Several addresses or networks are separated with commas. With a malformed value the lobby doesn't start.

Apply the change:

```bash
docker compose --profile prod up -d
```

### 3. Check the result

When a game server has registered, look at the `ip` fields:

```bash
curl http://127.0.0.1:8000/servers
```

They should be the public addresses of the game servers. `127.0.0.1` or `172.x.x.x` means that one of the steps above is missing.

## Updates

After a push to `main`, CI runs the tests and then publishes `soldankpp/lobby:latest` to Docker Hub. The server doesn't update by itself:

```bash
docker compose --profile prod pull
docker compose --profile prod up -d
```

If `docker-compose.yml` or `.env.example` changed, copy the new `docker-compose.yml` and add the new settings to `.env` first.

On start the container migrates the database, then runs the app. The server list is kept in memory, so it is empty after a restart until game servers register again.

Back up the database before an update that contains a migration:

```bash
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup.sql
```

## Troubleshooting

```bash
docker compose --profile prod ps
docker compose --profile prod logs lobby
```

If a migration fails, the app doesn't start and the error is in the logs. `docker compose down -v` deletes the database together with its data, don't use it on the server.
