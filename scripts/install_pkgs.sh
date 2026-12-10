#!/bin/bash
# Installs what the build and the tests need. Runs at the start of every Claude Code cloud session (see .claude/settings.json);
# does nothing on your own machine, where you install once by hand.
if [ "$CLAUDE_CODE_REMOTE" != "true" ]; then exit 0; fi
cd "$CLAUDE_PROJECT_DIR" || exit 1
pip install -q -r requirements.txt 2>/dev/null || pip install -q --break-system-packages -r requirements.txt || true
# the test tools, at exactly the versions in package-lock.json; npm ci changes no tracked file
if [ ! -d node_modules/jsdom ]; then npm ci --no-audit --no-fund --loglevel=error || true; fi
exit 0
