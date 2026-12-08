#SHELL := bash
#.ONESHELL:
#.SHELLFLAGS := -eu -o pipefail -c
#.DELETE_ON_ERROR:
#MAKEFLAGS += --warn-undefined-variables
#MAKEFLAGS += --no-builtin-rules

dev-up:
	docker compose up -d

dev-down:
	docker compose down

dev-build:
	docker compose build

prod-build:
	docker compose --env-file /home/ubuntu/.env -f production.yml build

prod-up:
	docker compose --env-file /home/ubuntu/.env -f production.yml up -d

prod-down:
	docker compose --env-file /home/ubuntu/.env -f production.yml down