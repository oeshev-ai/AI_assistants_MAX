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

## Memory contract on both implementations

A new behaviour policy belongs in the contract suite on both Fake and
Postgres, not only on Fake. The replace FK failure and the min_cosine
float32 mismatch stayed invisible while only Fake was asserted.

## Migration DML needs seeded branches

Every migration with DML is checked on seeded rows for every branch of
the condition, including negative cases. Apply on an empty database
checks syntax, not semantics. Migration 0006 dropped the `source_kind`
filter from the spec, and the empty apply did not show it because the
positive path never ran.

## Non-interactive SSH

A remote command without a closed stdin can hang until the session is killed.
Use `ssh -n` or redirect stdin from `/dev/null`, and set a timeout
(`ConnectTimeout` plus a local deadline).

`ssh host bash -s` reads the script from stdin, so do not pass `-n` there.
Give that call a timeout, and never start it without the script.

## Unification deletes preservation-wave parameters

A unification wave deletes the app overrides that a previous wave added
to preserve behaviour. Changing only the core default leaves the old
override in force. 3b-1c added TG pin kinds, retrieve min cosine, chat
parser, and reserve window. 3b-1b added VK embed retry 5/5.0. 3b-2
removed those overrides. `MEMORY_FILE_FACTS_INLINE` stays per platform
on purpose.

## Env checks use compose, not docker run --env-file

Do not validate a stand `.env` with `docker run --env-file`. Compose strips
trailing comments; `docker run` leaves them in the value. A failure of that
method is not an `.env` defect. Use `docker compose config` or a compose-parsed
copy. Do not paste full `compose config` into a report: it contains secrets.

## Corpus gold labels

Gold labels of a measurement corpus come from corpus construction, not from
a judge count. The judge measures coverage of those labels and does not
define the gold list. Attribution sentences and document-type metadata are
not fact-coverage labels: attribution is checked on the owner/named-third
axis, document type lives in `memory_files` and `search_memory`.

## Drift blocking before a wave

`python scripts/check_local_drift.py` with blocking != 0 is fixed before
the wave starts. A worktree is allowed only when the canon is clean and
HEAD equals origin/main.
