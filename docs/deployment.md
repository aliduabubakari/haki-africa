# Standalone backend

Use disk storage for a single-machine installation. SQLite stores jobs and their artifact catalogue, and a mounted directory or named volume holds generated files. SeaweedFS is an optional S3-compatible store for keeping large artifacts separately and giving the same backend an S3 interface. SQLite still holds the run catalogue in both modes. Keep SQLite and all processes that use it on one host. A multi-host deployment would need shared database infrastructure and an authenticated API.

## Next.js Playground

```bash
make playground-up
make playground-down
```

Next.js listens on loopback at port 3000 by default. It forwards the Playground’s API and download requests to FastAPI on the internal Docker network. FastAPI owns the review rules, run queue, and artifact catalogue. The Next.js container needs no data or S3 credentials.

Use `STORAGE=seaweedfs`, or `STORAGE=aistor MINIO_LICENSE_FILE="/absolute/path/to/minio.license"`, on both Make targets to select the corresponding backend profile. Pass `MICS_FILE="/absolute/path/to/hl.sav"` when starting either profile to enable the observed survey benchmark. For Stata, set `MICS_FORMAT=dta` as well. Set `HAKI_FRONTEND_PORT` to change the published frontend port.

For local development, start FastAPI and the embedded worker with `make run`, then use `make frontend-dev` in a second terminal. The frontend requires Node.js 20.9 or later. `make frontend-check` performs TypeScript checks and builds the application. The original Python-served Playground is available from the FastAPI root on port 8765. [Next.js installation requirements](https://nextjs.org/docs/app/getting-started/installation)

## Run locally or in Docker

```bash
make run
# Or with Docker Engine and Compose:
make docker-up
```

Open [the Playground](http://127.0.0.1:8765). `make docker-down` stops the services and retains the named volume. Use `HAKI_PORT=9000 make docker-up` for a different loopback port. Docker installs dependencies from `uv.lock`; the image runs as a non-root user. The default container includes the simulator, Fairlearn, observed evaluation, resampling, and the copula. Use `HAKI_WITH_GAN=1 make docker-up` for the optional CTGAN build. Linux x86-64 and ARM64 use PyTorch’s CPU wheels from its official index. Image installation needs access to package and image registries. With the image built, the default filesystem workflow runs without external services.

Install a wheel with the relevant extras for local use. `haki-africa playground` starts the API with an embedded worker. Run `haki-africa serve` and `haki-africa worker` separately to mirror Docker. Both must use the same `HAKI_STATE_DIR`; the default is `runs/playground`. Keep that directory to retain locally saved experiments.

## Optional S3 storage

Stop the disk profile before using the same port for S3.

```bash
make docker-down
make docker-s3-up
```

The Make target generates local credentials in the ignored `.haki-s3.env` file. SeaweedFS uses an internal Compose network and a named volume. This profile has its own SQLite state volume so switching profiles leaves both histories intact. `make docker-s3-down` retains both the run catalogue and objects. Keep the environment file with the deployment; SeaweedFS seeds its credentials on first setup. [SeaweedFS standalone storage](https://github.com/seaweedfs/seaweedfs/wiki/Quick-Start-with-weed-mini), [Compose named volumes](https://docs.docker.com/reference/compose-file/volumes/).

To supply an existing S3-compatible service, install the `storage` extra and configure `HAKI_ARTIFACT_STORAGE=s3`, `HAKI_S3_BUCKET`, and optionally `HAKI_S3_ENDPOINT` on both processes. Configure credentials through the normal AWS provider chain. Use a new state directory when changing an existing deployment's bucket or storage backend. The backend does not migrate objects automatically.

## Optional MinIO AIStor

AIStor Free supports a single node and requires a license from MinIO. Download the license from the free-tier signup and keep it outside the repository. The profile uses a pinned AIStor image, a separate SQLite volume, and an object volume. The license is mounted read-only. [AIStor container setup](https://docs.min.io/aistor/installation/container/install/), [AIStor Free license details](https://docs.min.io/aistor/operations/licenses/).

Stop any disk or SeaweedFS profile using the same port first, or set a different `HAKI_PORT`.

```bash
MINIO_LICENSE_FILE="/absolute/path/to/minio.license" make docker-aistor-up
MINIO_LICENSE_FILE="/absolute/path/to/minio.license" make docker-aistor-down
```

Haki creates the artifact bucket if needed and checks that it is writable before the API and worker start. The profile generates credentials in the ignored `.haki-aistor.env` file. Keep this file when restarting the deployment. S3 and the AIStor console remain on the internal Docker network. AIStor Free does not provide server-side encryption at rest. Haki publishes only the generated run outputs described below. Keep original MICS microdata in the local read-only mount.

## Observed MICS benchmarking

```bash
MICS_FILE="/absolute/path/to/hl.sav" make docker-up
# For Stata, add MICS_FORMAT=dta and point MICS_FILE at the .dta file.
```

The optional Compose override mounts the input read-only into both containers. The app hashes the file when a job is submitted and the worker verifies the fingerprint before and after the benchmark. Observed artifacts are aggregate results, a notebook, and a Python replay script. The input file is excluded from the Docker build context and the artifact store. For local, non-Docker use, set `HAKI_OBSERVED_SOURCE` to an authorised file or pass `--observed-source` to the CLI.

To enable **Add household context** in the Next.js Playground, supply the companion household file from the same survey release.

```bash
MICS_FILE="/absolute/path/to/hl.sav" \
MICS_HOUSEHOLD_FILE="/absolute/path/to/hh.sav" make playground-up
```

The worker and API mount both files read-only. Use `MICS_FORMAT=dta` for two Stata files, or `MICS_HOUSEHOLD_FORMAT` if the household file format differs. For a local service set `HAKI_OBSERVED_HOUSEHOLD` or pass `--observed-household`. Explore Data shows the household join coverage, sources, fingerprints and distributions. The household profile serves aggregate statistics. Runs started from that profile verify both fingerprints.

**Explore data** profiles the simulated training records before a run. It shows the first five study records, completeness by field, feature distributions, and differences across recorded groups. A configured Ghana MICS file is profiled on the local deployment. The five-row survey preview excludes household, cluster and respondent identifiers and is served without caching. Observed run artifacts still contain aggregates and replay files. Installations without local microdata show the bundled aggregate audit, including survey-weighted estimates and the diagnostic household split. The benchmark uses its own survey-cluster folds. When an observed experiment starts from the explorer, the API checks that the file still matches the profiled fingerprint.

## API for the frontend

| Endpoint | Contract |
| --- | --- |
| `GET /api/health` | Readiness of the job catalogue and configured artifact store |
| `GET /api/context` | Scenario, model choices, original comparison results, observed configuration |
| `POST /api/preview` | Resolved training cell counts, simulated dataset profile, and method eligibility |
| `POST /api/datasets/simulated` | Profile of the exact simulated training data, including the first five study records and field distributions |
| `GET /api/datasets/mics-jhs1` | Ghana MICS JHS 1 profile and optional household coverage and provenance, or the bundled aggregate audit without local files |
| `POST /api/runs`, `POST /api/observed-runs` | Validate input and return an HTTP 202 run ID |
| `GET /api/runs?limit=20&offset=0` | Persisted run summaries and the count of simulations that can be cleared |
| `DELETE /api/runs/simulated` | Clear finished simulated runs and their stored artifacts |
| `GET /api/runs/{id}` | Queued, running, complete, or failed state. Completed runs include results and downloadable artifact metadata. |
| `GET /api/runs/{id}/artifacts/{kind}` | Download metrics or a notebook. Simulated runs also include generation audits and manifests. The `bundle` contains the complete published run. |

For new simulation runs, the catalogue also exposes the individual `script`, `ipynb`, `experiment`, `scenario` and `dataset-*` artifacts. For example, `dataset-reference_test` downloads the generated reference test CSV. The existing `notebook` ZIP includes all files needed by the notebook and script. Keep the two JSON files beside a separately downloaded notebook or script. To replay from Python, run `python replay.py --output /path/to/new-results`. An observed run exposes its `script` and standalone `notebook`. Its script requires the authorised local survey file as the first argument.

The machine-readable contract is at `/openapi.json`. The current deployment binds its published port to loopback. Keep that boundary for this single-user setup.

## Recovery and backups

Run history can clear completed or failed simulations and remove their artifacts from disk or S3. Built-in simulation examples, observed runs, the local MICS file, packaged reference results, and queued or running jobs stay available. If storage is unavailable during cleanup, the affected simulations are hidden from history and can be cleared again when storage recovers.

The API saves the resolved scenario and experiment in SQLite before acknowledging a submission. A worker renews its claim while it runs. If a worker exits unexpectedly, a later worker can reclaim the job after the 90-second lease expires. Each attempt writes to its own artifact prefix. The API exposes artifacts only after the current claim successfully records completion. Interrupted attempts can leave unreferenced objects, which are safe to remove during offline maintenance after checking the catalogue.

Stop the services before backing up the state volume. Back up the SQLite catalogue and its corresponding artifacts together. In S3 mode, that means the state volume and the object store volume or bucket. Keep the original v0.1 reference separately as a versioned comparison.
