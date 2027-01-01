# fpl-api on Docker Desktop

Use Linux containers. The Compose file here runs an isolated API check on the Docker host. The home network stack belongs in fpl-deploy.

## Local check in PowerShell

Copy the template once. Use a new random database password and a separate random Django key of at least 50 characters. Keep this file private and retain it between restarts.

```powershell
Copy-Item -LiteralPath .env.example -Destination .env.check
notepad .env.check
```

After saving the values, run these commands from the repository root.

```powershell
docker compose --env-file .env.check build init
docker compose --env-file .env.check up -d
docker compose --env-file .env.check logs -f init
```

The first run downloads player histories from FPL and calculates historical predictions. Allow several minutes. Once init exits successfully, open [API docs](http://localhost:8000/api/docs/) and [readiness](http://localhost:8000/health/ready/). If the feed fails, check the init logs and rerun the up command. An interrupted install can retry. An existing season with no import marker and incomplete data needs manual inspection.

To stop, run `docker compose --env-file .env.check down`. Keep the named database volume. Back up the database before upgrades. Keep the same password for an existing volume.

## Image contract

The image defaults to production. Set POSTGRES_HOST, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, DJANGO_SECRET_KEY and DJANGO_ALLOWED_HOSTS at runtime. POSTGRES_PORT defaults to 5432. List permitted hostnames or IPs separated by commas without ports. FPL_MANAGER_IDS optionally supplies comma-separated manager defaults.

1. Wait for PostgreSQL 16 to accept connections. Keep its port private.
2. Run `init` once per upgrade. It applies migrations and bootstraps empty databases. A successful existing install skips the download.
3. Start `api` on internal port 8000. Probe `/health/live/` for the process and `/health/ready/` for initialised data.
4. Start one `scheduler` after readiness. It checks for stale data on startup and then follows reload_full_cache_time in properties.ini.

Production maintenance writes require a Django staff account. Create one with `docker compose --env-file .env.check exec api python manage.py createsuperuser`. For the web integration, proxy /api/, /admin/ and /fpl/static/ through the same origin. Use a staff session and send the X-CSRFToken header for writes. Use HTTPS for network logins and set DJANGO_SECURE_COOKIES=1 when serving over HTTPS.

## Releases

Enable deploy.yml in GitHub Actions and configure DOCKER_HUB_USERNAME and DOCKER_HUB_ACCESS_TOKEN with push access to the private Docker Hub repository jprendiville/python-repos. Rotate credentials previously tracked in Git before deployment.

Push a stable tag such as 1.0.0 or v1.0.0 on a commit reachable from main. The API workflow publishes the tested Linux image under both `api-1.0.0` and `api-latest`. Reserve `web-1.0.0` and `web-latest` for the frontend. The unprefixed `latest` points to the legacy application.

On each desktop, sign in to Docker Hub with an account that can pull from the private repository. After the first release, pull the version you want with `docker pull jprendiville/python-repos:api-1.0.0`. Pin each service's version separately in fpl-deploy.
