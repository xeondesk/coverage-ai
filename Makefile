# Makefile
UV ?= uv
UVX ?= uvx
PYTHON ?= $(UV) run python
PYTEST ?= $(UV) run pytest
DOCKER ?= docker

COVERAGE_FAIL_UNDER ?= 65
PYTEST_OPTS ?= --log-cli-level=INFO
DOCKER_IMAGE ?= khulnasoft/coveragent
DOCKER_TAG ?= latest
DOCKER_PLATFORM ?= linux/amd64
TERMINAL_SCRIPT := scripts/terminal-resilience.sh
TMUX_SESSION ?= work
TERMINAL_STATUS_LINES ?= 20

SETTINGS_DIR := src/coveragent/settings
TOML_FILES := $(foreach f,$(wildcard $(SETTINGS_DIR)/*.toml),--add-data "$(f):.")
DIFF_COVER_TEMPLATES = $(shell $(PYTHON) -c "import pathlib, diff_cover; print(pathlib.Path(diff_cover.__file__).parent / 'templates')")

.DEFAULT_GOAL := test
.PHONY: help test e2e-test all-test format build setup-installer installer clean e2e-docker-build-push \
	terminal-attach terminal-ssh-config terminal-watch terminal-status

help:
	@echo "Usage: make <target>"
	@echo ""
	@echo "  test                   Run unit tests with coverage (min $(COVERAGE_FAIL_UNDER)%)"
	@echo "  e2e-test               Run Docker e2e tests"
	@echo "  all-test               Run unit tests and Docker e2e tests"
	@echo "  format                 Format Python sources with Black"
	@echo "  build                  Build wheel and sdist with uv"
	@echo "  setup-installer        Sync dev dependencies needed by PyInstaller"
	@echo "  installer              Build the coveragent executable with PyInstaller"
	@echo "  clean                  Remove generated reports, caches and build artifacts"
	@echo "  e2e-docker-build-push  Build, run and push the e2e Docker image"
	@echo "  terminal-attach        Attach to or create the $(TMUX_SESSION) tmux session"
	@echo "  terminal-ssh-config    Configure SSH keepalive in ~/.ssh/config"
	@echo "  terminal-watch         Stream network interface events"
	@echo "  terminal-status        Show recent network events (last $(TERMINAL_STATUS_LINES))"

# Run unit tests with Pytest
test:
	$(PYTEST) \
		-m "not e2e_docker" \
		--junitxml=testLog.xml \
		--cov=coveragent \
		--cov-config=pyproject.toml \
		--cov-report=xml:cobertura.xml \
		--cov-report=term \
		--cov-fail-under=$(COVERAGE_FAIL_UNDER) \
		$(PYTEST_OPTS)

e2e-test:
	$(PYTEST) \
		-m "e2e_docker" \
		--capture=no \
		--junitxml=testLog_e2e.xml \
		$(PYTEST_OPTS)

# Run all test suites
all-test: test e2e-test

# Use Python Black to format python files
format:
	$(UVX) black .

# Generate wheel file using UV build command
build:
	$(UV) build

setup-installer:
	$(UV) sync --dev

# Build an executable using Pyinstaller
installer:
	$(UV) run pyinstaller \
		--add-data "src/coveragent/version.txt:." \
		$(TOML_FILES) \
		--add-data "build_helpers/anthropic_tokenizer.json:litellm/litellm_core_utils/tokenizers" \
		--add-data "$(DIFF_COVER_TEMPLATES):diff_cover/templates" \
		--hidden-import=tiktoken_ext.openai_public \
		--hidden-import=tiktoken_ext \
		--hidden-import=wandb \
		--hidden-import=tree_sitter \
		--collect-submodules litellm.rust_bridge.host \
		--onefile \
		--name coveragent \
		src/coveragent/main.py

clean:
	rm -rf .coverage coverage.xml cobertura.xml testLog.xml testLog_e2e.xml \
		.pytest_cache build dist coveragent.spec

# Build the coveragent installer Docker image (linux/amd64), run the
# installer inside it to produce dist/coveragent, and push to the registry.
# Override with: make e2e-docker-build-push DOCKER_IMAGE=org/name DOCKER_TAG=v1.0.0
e2e-docker-build-push:
	$(DOCKER) build --platform $(DOCKER_PLATFORM) -t $(DOCKER_IMAGE):$(DOCKER_TAG) -f Dockerfile .
	mkdir -p dist
	$(DOCKER) run --platform $(DOCKER_PLATFORM) --rm --volume "$(CURDIR)/dist:/app/dist" $(DOCKER_IMAGE):$(DOCKER_TAG)
	$(DOCKER) push $(DOCKER_IMAGE):$(DOCKER_TAG)

terminal-attach:
	TMUX_SESSION="$(TMUX_SESSION)" $(TERMINAL_SCRIPT) attach

terminal-ssh-config:
	$(TERMINAL_SCRIPT) ssh-config

terminal-watch:
	$(TERMINAL_SCRIPT) watch

terminal-status:
	$(TERMINAL_SCRIPT) status "$(TERMINAL_STATUS_LINES)"
