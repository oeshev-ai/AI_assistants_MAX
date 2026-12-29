# Agent rules

## Local Docker image tag

Do not set `$env:APP_IMAGE` or `export APP_IMAGE` in a persistent shell.

Cursor agent Shell keeps environment across calls. Parallel shells do not
share unset. A manual unset does not remove the source. A leftover tag twice
built the wrong checkout under another platform's tag.

Pass the tag only inline on one compose command. The parent shell must stay
unset. Example:

```
cmd /c "set APP_IMAGE=ai-assistans-max:<sha7>&& docker compose --profile arq --profile memory build"
```

After a build, check `direct_url.json` and the digest of bot and worker.
Before smoke, run `python scripts/check_local_drift.py`.
