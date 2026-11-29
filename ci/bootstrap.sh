#!/usr/bin/env bash
# Lab 8 one-command setup (GitHub Actions runner, Codespace or any Docker host):
#   SonarQube (+ token, quality gate, webhook) -> public tunnels -> Jenkins (plugins, JCasC, job).
# Optional env: REPO_URL, SLACK_TOKEN, SLACK_WORKSPACE, JIRA_SITE, JIRA_WEBHOOK_URL, JIRA_SECRET,
#               JENKINS_ADMIN_PASSWORD (random if unset), TRIGGER_FIRST_BUILD=1
set -euo pipefail
cd "$(dirname "$0")"

REPO_URL="${REPO_URL:-$(git config --get remote.origin.url)}"; REPO_URL="${REPO_URL%.git}"
SONAR_ADMIN_PASSWORD="${SONAR_ADMIN_PASSWORD:-$(openssl rand -hex 12)Aa1!}"
JENKINS_ADMIN_PASSWORD="${JENKINS_ADMIN_PASSWORD:-$(openssl rand -hex 16)}"
SQ=http://localhost:9000
GATE="Lab8 Gate"
touch .env

tunnel_url() {  # $1 = compose service; starts it and prints its public URL
  local u="" attempt
  for attempt in 1 2 3; do
    docker compose up -d "$1" >/dev/null 2>&1
    for _ in $(seq 1 60); do
      u=$(docker compose logs "$1" 2>&1 | grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' | tail -1 || true)
      [ -n "$u" ] && { echo "$u"; return 0; }; sleep 3
    done
    echo "   $1: no URL yet (attempt $attempt), restarting" >&2
    docker compose logs --tail 15 "$1" >&2 || true
    docker compose rm -sf "$1" >/dev/null 2>&1 || true
  done
  return 1
}

echo "==> 1/5 Starting SonarQube"
docker compose up -d sonarqube
until curl -fs "$SQ/api/system/status" | grep -q '"status":"UP"'; do sleep 5; echo "   waiting for SonarQube..."; done

echo "==> 2/5 Configuring SonarQube (token, quality gate, webhook)"
curl -fs -u admin:admin -X POST "$SQ/api/users/change_password" \
  --data-urlencode login=admin --data-urlencode previousPassword=admin \
  --data-urlencode "password=$SONAR_ADMIN_PASSWORD" >/dev/null
A=(-u "admin:$SONAR_ADMIN_PASSWORD")
# Standard Experience mode -> classic metrics (maintainability rating, code smells)
curl -s "${A[@]}" -X POST "$SQ/api/settings/set" -d key=sonar.multi-quality-mode.enabled -d value=false >/dev/null || true
# Project pages can be viewed without logging in (read-only lab screenshots)
curl -s "${A[@]}" -X POST "$SQ/api/settings/set" -d key=sonar.forceAuthentication -d value=false >/dev/null || true
SONAR_TOKEN=$(curl -fs "${A[@]}" -X POST "$SQ/api/user_tokens/generate" -d name=jenkins -d type=GLOBAL_ANALYSIS_TOKEN \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["token"])')
curl -s "${A[@]}" -X POST "$SQ/api/qualitygates/create" --data-urlencode "name=$GATE" >/dev/null || true
cond() { curl -s "${A[@]}" -X POST "$SQ/api/qualitygates/create_condition" --data-urlencode "gateName=$GATE" \
           -d metric="$1" -d op="$2" -d error="$3" >/dev/null || true; }
cond new_coverage LT 80              # Coverage on new code >= 80%
cond coverage LT 80                  # Overall coverage >= 80% (also applies on the first analysis)
cond new_maintainability_rating GT 2 # Maintainability rating on new code >= B
cond sqale_rating GT 2               # Overall maintainability rating >= B
cond code_smells GT 100              # Code smells <= 100
# A new gate starts with SonarQube's default conditions; keep only the lab's conditions
curl -s "${A[@]}" -G "$SQ/api/qualitygates/show" --data-urlencode "name=$GATE" | python3 -c '
import json,sys
keep={"new_coverage","coverage","new_maintainability_rating","sqale_rating","code_smells"}
for c in json.load(sys.stdin)["conditions"]:
    if c["metric"] not in keep: print(c["id"])' | while read -r cid; do
  curl -fs "${A[@]}" -X POST "$SQ/api/qualitygates/delete_condition" -d id="$cid" >/dev/null
done
curl -fs "${A[@]}" -X POST "$SQ/api/qualitygates/set_as_default" --data-urlencode "name=$GATE" >/dev/null
# Jenkins sits on the private Docker network; allow SonarQube to call it back (quality gate webhook)
curl -s "${A[@]}" -X POST "$SQ/api/settings/set" -d key=sonar.validateWebhooks -d value=false >/dev/null || true
curl -fs "${A[@]}" -X POST "$SQ/api/webhooks/create" -d name=jenkins \
  -d url=http://jenkins:8080/sonarqube-webhook/ >/dev/null
echo "   Webhooks: $(curl -s "${A[@]}" "$SQ/api/webhooks/list" | python3 -c 'import json,sys;print([w["url"] for w in json.load(sys.stdin)["webhooks"]])')"
echo "   Quality gate \"$GATE\":"
curl -s "${A[@]}" -G "$SQ/api/qualitygates/show" --data-urlencode "name=$GATE" \
  | python3 -c 'import json,sys;[print("    -",c["metric"],c["op"],c["error"]) for c in json.load(sys.stdin)["conditions"]]'

echo "==> 3/5 Opening public tunnels"
JENKINS_URL_PUBLIC=$(tunnel_url tunnel-jenkins)
SONAR_URL_PUBLIC=$(tunnel_url tunnel-sonar) || SONAR_URL_PUBLIC="(unavailable)"

cat > .env <<ENV
REPO_URL=$REPO_URL
SONAR_TOKEN=$SONAR_TOKEN
JENKINS_ADMIN_PASSWORD=$JENKINS_ADMIN_PASSWORD
JENKINS_PUBLIC_URL=$JENKINS_URL_PUBLIC/
SONAR_PUBLIC_URL=$SONAR_URL_PUBLIC/
SLACK_TOKEN=${SLACK_TOKEN:-not-set}
SLACK_WORKSPACE=${SLACK_WORKSPACE:-}
JIRA_SITE=${JIRA_SITE:-}
JIRA_WEBHOOK_URL=${JIRA_WEBHOOK_URL:-}
JIRA_SECRET=${JIRA_SECRET:-not-set}
ENV
chmod 600 .env

echo "==> 4/5 Building and starting Jenkins (plugins + JCasC)"
docker compose up -d --build jenkins
J=(-u "admin:$JENKINS_ADMIN_PASSWORD")
until curl -fs "${J[@]}" http://localhost:8080/job/microblog-pipeline/api/json >/dev/null; do sleep 5; echo "   waiting for Jenkins..."; done
docker compose logs jenkins 2>&1 | grep -E "Jira Cloud site configured|SEVERE|ConfiguratorException" || true

if [ "${TRIGGER_FIRST_BUILD:-0}" = "1" ]; then
  CRUMB=$(curl -fs "${J[@]}" -c /tmp/jcookies http://localhost:8080/crumbIssuer/api/json \
          | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["crumbRequestField"]+":"+d["crumb"])')
  curl -fs "${J[@]}" -b /tmp/jcookies -H "$CRUMB" -X POST http://localhost:8080/job/microblog-pipeline/build
  echo "   First build triggered"
fi

echo "==> 5/5 Done"
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
  { echo "### Lab 8 stack"; echo "- Jenkins: $JENKINS_URL_PUBLIC/job/microblog-pipeline/";
    echo "- SonarQube: $SONAR_URL_PUBLIC/dashboard?id=microblog";
    echo "- GitHub webhook payload URL: $JENKINS_URL_PUBLIC/github-webhook/"; } >> "$GITHUB_STEP_SUMMARY"
fi
cat <<MSG

  Jenkins (read-only for visitors) : $JENKINS_URL_PUBLIC/job/microblog-pipeline/
  SonarQube (read-only for visitors): $SONAR_URL_PUBLIC/dashboard?id=microblog
  GitHub webhook payload URL        : $JENKINS_URL_PUBLIC/github-webhook/

MSG
