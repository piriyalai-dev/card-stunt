#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
fixture_dir=$(mktemp -d)
trap 'rm -rf "$fixture_dir"' EXIT
mkdir "$fixture_dir/scripts" "$fixture_dir/bin"
cp rollback.sh docker-compose.app.yml "$fixture_dir/"
cp scripts/stand-deploy-guard.sh "$fixture_dir/scripts/"

cat > "$fixture_dir/bin/docker" <<'SH'
#!/usr/bin/env bash
case "$1 $2" in
    "service ls") printf 'review_app_backend\n' ;;
    "service inspect") printf 'STAND_STUDIO_V1_WRITES_ENABLED=%s\n' "$CURRENT_ACTIVATION" ;;
    "image inspect")
        if [[ "${4:-}" == --format && "$3" == *:0310310 ]]; then
            printf '031\n'
        fi
        ;;
    *) exit 1 ;;
esac
SH
chmod +x "$fixture_dir/bin/docker"

cat > "$fixture_dir/.env" <<'ENV'
ENV_NAME=review
POSTGRES_USER=review_user
POSTGRES_PASSWORD=fixture_password
POSTGRES_DB=review_db
STAND_STUDIO_V1_WRITES_ENABLED=true
STAND_WRITES_PAUSED=true
ENV

(
    cd "$fixture_dir"
    set -a; source ./.env; set +a
    rendered=$(docker stack config -c docker-compose.app.yml)
    grep -q 'STAND_STUDIO_V1_WRITES_ENABLED: "true"' <<< "$rendered"
    grep -q 'STAND_WRITES_PAUSED: "true"' <<< "$rendered"

    export PATH="$fixture_dir/bin:$PATH"
    export CURRENT_ACTIVATION=true
    if output=$(bash ./rollback.sh 0300300 --dry-run 2>&1); then
        echo "Legacy image passed the activated rollback guard" >&2
        exit 1
    fi
    grep -q 'Rejected pixelstand-review-backend:0300300' <<< "$output"
    bash ./rollback.sh 0310310 --dry-run

    sed -i 's/STAND_STUDIO_V1_WRITES_ENABLED=true/STAND_STUDIO_V1_WRITES_ENABLED=false/' .env
    if output=$(bash ./rollback.sh 0310310 --dry-run 2>&1); then
        echo "An active service accepted a deployment with activation disabled" >&2
        exit 1
    fi
    grep -q 'Keep STAND_STUDIO_V1_WRITES_ENABLED=true in .env' <<< "$output"

    export CURRENT_ACTIVATION=false
    bash ./rollback.sh 0300300 --dry-run
)
