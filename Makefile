.PHONY: up down logs reset topics seed test lint docs-check obs up-obs ps

# First run copies the tracked template, so a clean clone needs no manual step.
up:
	@test -f .env || cp .env.example .env
	docker compose -f infra/docker-compose.yml up -d --build
	@echo "Stack up. API: http://localhost:$${API_PORT:-8000}/api/health"

down:
	docker compose -f infra/docker-compose.yml down

logs:
	docker compose -f infra/docker-compose.yml logs -f --tail=100

reset:
	docker compose -f infra/docker-compose.yml down -v
	@$(MAKE) up

topics:
	docker compose -f infra/docker-compose.yml exec kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --list

seed:
	docker compose -f infra/docker-compose.yml exec api python -m app.seed_demo

test:
	@if [ -x .venv/bin/python ]; then .venv/bin/python -m pytest -q; else python -m pytest -q; fi

lint:
	python -m compileall -q app consumers simulators

docs-check:
	@if [ -x .venv/bin/python ]; then .venv/bin/python audit_docs.py && .venv/bin/python check_links.py; else python3 audit_docs.py && python3 check_links.py; fi

up-obs:
	docker compose -f infra/docker-compose.yml -f infra/docker-compose.obs.yml --profile obs up -d

ps:
	docker compose -f infra/docker-compose.yml ps