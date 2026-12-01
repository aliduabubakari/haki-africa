.DEFAULT_GOAL := help

UV ?= uv
HAKI_PORT ?= 8765
HAKI_FRONTEND_PORT ?= 3000
STORAGE ?= disk
HAKI_WITH_GAN ?= 0
MICS_FORMAT ?= sav
S3_ENV ?= .haki-s3.env
AISTOR_ENV ?= .haki-aistor.env
EXTRAS := --extra ml --extra observed --extra web --extra storage --extra test
ifeq ($(HAKI_WITH_GAN),1)
EXTRAS += --extra gan
endif
ifneq ($(strip $(MICS_FILE)),)
MICS_OVERRIDE := -f compose.mics.yaml
endif
ifneq ($(strip $(MICS_HOUSEHOLD_FILE)),)
MICS_OVERRIDE += -f compose.household.yaml
endif
ifeq ($(PLAYGROUND),1)
FRONTEND_OVERRIDE := -f compose.frontend.yaml
endif
COMPOSE := docker compose -f compose.yaml
S3_COMPOSE := docker compose --env-file $(S3_ENV) -f compose.yaml -f compose.s3.yaml
AISTOR_COMPOSE := docker compose --env-file $(AISTOR_ENV) -f compose.yaml -f compose.aistor.yaml
export HAKI_PORT HAKI_FRONTEND_PORT HAKI_WITH_GAN MICS_FILE MICS_FORMAT MICS_HOUSEHOLD_FILE MICS_HOUSEHOLD_FORMAT MINIO_LICENSE_FILE

.PHONY: help setup run test build docker-up docker-down docker-logs docker-s3-up docker-s3-down docker-aistor-up docker-aistor-down playground-up playground-down frontend-dev frontend-check

help:
	@printf '%s\n' 'make setup          Install locked local dependencies' \
	 'make run            Start the local FastAPI server and worker' \
	 'make playground-up Start Next.js, API and worker in Docker (STORAGE=disk|seaweedfs|aistor)' \
	 'make playground-down Stop the selected stack and retain data' \
	 'make frontend-dev   Start Next.js development server against the running API' \
	 'make frontend-check Type-check and build Next.js' \
	 'make test           Run backend and engine tests' \
	 'make build          Build the Python wheel' \
	 'make docker-up      Start API and worker with disk storage' \
	 'make docker-s3-up   Start API, worker and SeaweedFS' \
	 'make docker-logs    Follow Compose logs' \
	 'make docker-down    Stop disk-backed services and retain data' \
	 'make docker-s3-down Stop SeaweedFS services and retain data' \
	 'make docker-aistor-up MINIO_LICENSE_FILE=/absolute/path/minio.license' \
	 'make docker-aistor-down Stop AIStor services and retain data'

setup:
	$(UV) sync --frozen $(EXTRAS)

run: setup
	$(UV) run --no-sync haki-africa playground --port $(HAKI_PORT)

test: setup
	$(UV) run --no-sync python -m unittest discover -s tests -v

build:
	$(UV) build --wheel

docker-up:
	$(COMPOSE) $(MICS_OVERRIDE) $(FRONTEND_OVERRIDE) up -d --build --wait

docker-down:
	$(COMPOSE) $(MICS_OVERRIDE) $(FRONTEND_OVERRIDE) down

docker-logs:
	$(COMPOSE) $(MICS_OVERRIDE) logs -f

$(S3_ENV) $(AISTOR_ENV):
	@umask 077; python3 -c 'import secrets; print("HAKI_S3_ACCESS_KEY=haki-"+secrets.token_hex(8)); print("HAKI_S3_SECRET_KEY="+secrets.token_hex(24))' > "$@"

docker-s3-up: $(S3_ENV)
	$(S3_COMPOSE) $(MICS_OVERRIDE) $(FRONTEND_OVERRIDE) up -d --build --wait

docker-s3-down: $(S3_ENV)
	$(S3_COMPOSE) $(MICS_OVERRIDE) $(FRONTEND_OVERRIDE) down

docker-aistor-up:
	@test -n "$(MINIO_LICENSE_FILE)" && test -f "$(MINIO_LICENSE_FILE)" && test -r "$(MINIO_LICENSE_FILE)" && test -s "$(MINIO_LICENSE_FILE)" || { printf '%s\n' 'Set MINIO_LICENSE_FILE to a readable, nonempty AIStor license file.' >&2; exit 1; }
	@$(MAKE) "$(AISTOR_ENV)"
	$(AISTOR_COMPOSE) $(MICS_OVERRIDE) $(FRONTEND_OVERRIDE) up -d --build --wait

docker-aistor-down:
	$(AISTOR_COMPOSE) $(MICS_OVERRIDE) $(FRONTEND_OVERRIDE) down

ifeq ($(STORAGE),disk)
PLAYGROUND_TARGET := docker
else ifeq ($(STORAGE),seaweedfs)
PLAYGROUND_TARGET := docker-s3
else ifeq ($(STORAGE),aistor)
PLAYGROUND_TARGET := docker-aistor
endif

playground-up playground-down:
	@test -n "$(PLAYGROUND_TARGET)" || { printf '%s\n' 'Set STORAGE to disk, seaweedfs or aistor.' >&2; exit 1; }
	$(MAKE) $(PLAYGROUND_TARGET)-$(@:playground-%=%) PLAYGROUND=1

frontend-dev:
	npm --prefix frontend ci
	HAKI_API_ORIGIN="$${HAKI_API_ORIGIN:-http://127.0.0.1:$(HAKI_PORT)}" npm --prefix frontend run dev -- --port $(HAKI_FRONTEND_PORT)

frontend-check:
	npm --prefix frontend ci
	npm --prefix frontend run check
	npm --prefix frontend run build
