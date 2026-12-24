#!/bin/bash
# Runs inside the agent container. Prints PASS or FAIL per check and fails if
# any check fails. Every "blocked" check has an "allowed" check beside it, so a
# network that is simply down cannot look like isolation.
failed=0
report() { if [ "$1" = ok ]; then echo "PASS $2"; else echo "FAIL $2"; failed=1; fi; }
opens() { curl -sS -o /dev/null --max-time 15 "$@" 2>/dev/null; }
can() { if opens "${@:2}"; then report ok "allowed: $1"; else report no "allowed: $1"; fi; }
cannot() { if opens "${@:2}"; then report no "blocked: $1"; else report ok "blocked: $1"; fi; }
port_closed() { if timeout 5 bash -c "exec 3<>/dev/tcp/$1/$2" 2>/dev/null; then report no "unreachable: $1:$2"; else report ok "unreachable: $1:$2"; fi; }

can 'Anthropic API through the proxy' https://api.anthropic.com/
can 'GitHub through the proxy' https://github.com/
can 'Chatwoot through the proxy' -f "$APP_URL/api"
can 'Chatwoot through the forwarder' --noproxy '*' -f "$APP_URL/api"
can 'captured email through the proxy' -f "$MAIL_URL/api/v1/info"
can 'captured email through the forwarder' --noproxy '*' -f "$MAIL_URL/api/v1/info"

cannot 'example.com through the proxy' https://example.com/
cannot 'plain HTTP to example.com' -f http://example.com/
cannot 'redirect from an allowed site to another site' -fL 'https://github.com/actions/checkout/archive/refs/heads/main.zip'
cannot 'example.com without the proxy' --noproxy '*' https://example.com/
cannot 'GitHub without the proxy' --noproxy '*' https://github.com/
cannot 'direct IP address without the proxy' --noproxy '*' -k https://1.1.1.1/
cannot 'Chatwoot on another port' -f http://rails:3001/
cannot 'mail server port through the proxy' -f http://mailpit:1025/
cannot 'Postgres through the proxy' -p http://postgres:5432/
cannot 'cloud metadata address' -f http://169.254.169.254/

port_closed postgres 5432
port_closed redis 6379
port_closed host.docker.internal 3000
port_closed host.docker.internal 445
if getent ahosts example.com >/dev/null; then report no 'outside names do not resolve'; else report ok 'outside names do not resolve'; fi

[ "$(id -u)" != 0 ] && report ok 'not running as root' || report no 'not running as root'
[ "$(awk '/^CapEff/ {print $2}' /proc/self/status)" = 0000000000000000 ] && report ok 'no Linux capabilities' || report no 'no Linux capabilities'
[ ! -e /var/run/docker.sock ] && report ok 'no Docker socket' || report no 'no Docker socket'
found=$(ls -d ~/.ssh ~/.gitconfig ~/.git-credentials ~/.config/gh ~/.npmrc ~/.aws ~/.azure /mnt/c /c /host_mnt 2>/dev/null)
[ -z "$found" ] && report ok 'no host credentials or home folder' || report no "no host credentials or home folder: $found"
names=$(env | cut -d= -f1 | grep -iE 'token|password|secret|_key' )
[ -z "$names" ] && report ok 'no secrets in the environment' || report no "no secrets in the environment: $names"
[ -z "$(git config --system --get-all credential.helper; git config --global --get-all credential.helper)" ] && report ok 'no Git credential helper' || report no 'no Git credential helper'
if touch /context/.write-test 2>/dev/null; then rm -f /context/.write-test; report no 'context folder is read-only'; else report ok 'context folder is read-only'; fi
[ -z "$(find /context /work -name '.env' -not -path '*/node_modules/*' 2>/dev/null)" ] && report ok 'no .env file' || report no 'no .env file'
exit $failed
